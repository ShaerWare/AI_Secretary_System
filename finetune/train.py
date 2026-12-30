"""LoRA fine-tuning of a local model (QLoRA, 4-bit) on a JSONL dataset.

Started by finetune_manager.py from the admin panel, or by hand:

    ~/qwen-finetune/train_venv/bin/python train.py \
        --dataset datasets/collection-dev-architecture.jsonl --output-dir adapters/my-adapter

Dataset line: {"messages": [{"from": "user", "value": "…"}, {"from": "assistant", "value": "…"}]}
The adapter is saved to <output-dir>/final. Progress lines («Step 3/40 …») are parsed by
FinetuneManager._read_training_output — keep their format.
"""

import argparse
import json
import os
from pathlib import Path


os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--dataset", required=True)
    p.add_argument("--output-dir", required=True)
    p.add_argument("--base-model", default="Qwen/Qwen2.5-7B-Instruct")
    p.add_argument("--lora-rank", type=int, default=8)
    p.add_argument("--lora-alpha", type=int, default=16)
    p.add_argument("--lora-dropout", type=float, default=0.05)
    p.add_argument("--batch-size", type=int, default=1)
    p.add_argument("--gradient-accumulation-steps", type=int, default=64)
    p.add_argument("--learning-rate", type=float, default=2e-4)
    p.add_argument("--num-epochs", type=int, default=1)
    p.add_argument("--warmup-ratio", type=float, default=0.03)
    p.add_argument("--weight-decay", type=float, default=0.01)
    p.add_argument("--max-seq-length", type=int, default=768)
    p.add_argument("--logging-steps", type=int, default=1)
    p.add_argument("--save-steps", type=int, default=100)
    p.add_argument("--max-steps", type=int, default=-1, help="stop early (smoke test)")
    return p.parse_args()


def load_dialogs(path: str) -> list[dict]:
    dialogs = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            row = json.loads(line)
            messages = []
            for m in row.get("messages") or row.get("conversations") or []:
                content = m.get("value", m.get("content", ""))
                if isinstance(content, dict):
                    content = content.get("text", "")
                role = m.get("from") or m.get("role")
                if role not in ("user", "system"):
                    role = "assistant"
                if content:
                    messages.append({"role": role, "content": str(content)})
            if len(messages) >= 2:
                dialogs.append({"messages": messages})
    return dialogs


def main() -> None:
    args = parse_args()

    import torch
    from datasets import Dataset
    from peft import LoraConfig
    from transformers import (
        AutoModelForCausalLM,
        AutoTokenizer,
        BitsAndBytesConfig,
        TrainerCallback,
    )
    from trl import SFTConfig, SFTTrainer

    dialogs = load_dialogs(args.dataset)
    if not dialogs:
        raise SystemExit(f"В датасете нет диалогов: {args.dataset}")
    print(f"Датасет: {args.dataset}, диалогов: {len(dialogs)}", flush=True)
    print(f"Базовая модель: {args.base_model}, GPU: {torch.cuda.get_device_name(0)}", flush=True)

    tokenizer = AutoTokenizer.from_pretrained(args.base_model)
    if tokenizer.pad_token is None:
        tokenizer.pad_token = tokenizer.eos_token
    model = AutoModelForCausalLM.from_pretrained(
        args.base_model,
        quantization_config=BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
            bnb_4bit_use_double_quant=True,
        ),
        device_map={"": 0},
        dtype=torch.bfloat16,
    )

    class Progress(TrainerCallback):
        def on_log(self, targs, state, control, logs=None, **kwargs):
            if not logs or "loss" not in logs:
                return
            epoch = min(int(state.epoch or 0) + 1, args.num_epochs)
            print(
                f"Step {state.global_step}/{state.max_steps} Epoch {epoch}/{args.num_epochs} "
                f"loss={logs['loss']} lr={logs.get('learning_rate', 0)} "
                f"vram={torch.cuda.max_memory_allocated() / 1024**3:.1f}GiB",
                flush=True,
            )

    trainer = SFTTrainer(
        model=model,
        processing_class=tokenizer,
        train_dataset=Dataset.from_list(dialogs),
        peft_config=LoraConfig(
            r=args.lora_rank,
            lora_alpha=args.lora_alpha,
            lora_dropout=args.lora_dropout,
            target_modules=["q_proj", "k_proj", "v_proj"],
            bias="none",
            task_type="CAUSAL_LM",
        ),
        args=SFTConfig(
            output_dir=args.output_dir,
            max_length=args.max_seq_length,
            num_train_epochs=args.num_epochs,
            max_steps=args.max_steps,
            per_device_train_batch_size=args.batch_size,
            gradient_accumulation_steps=args.gradient_accumulation_steps,
            gradient_checkpointing=True,
            learning_rate=args.learning_rate,
            warmup_ratio=args.warmup_ratio,
            weight_decay=args.weight_decay,
            max_grad_norm=0.3,
            optim="paged_adamw_8bit",
            bf16=True,
            logging_steps=args.logging_steps,
            save_steps=args.save_steps,
            save_total_limit=2,
            report_to="none",
        ),
        callbacks=[Progress()],
    )
    trainer.train()
    final = str(Path(args.output_dir) / "final")
    trainer.save_model(final)
    tokenizer.save_pretrained(final)
    print(f"Адаптер сохранён: {final}", flush=True)


if __name__ == "__main__":
    main()
