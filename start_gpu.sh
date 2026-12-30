#!/bin/bash
# Запуск AI Secretary System на RTX 3060 (GPU 0, единственная)
# Orchestrator + XTTS; vLLM — только по флагу, локальную Qwen4 запускает админка (LLM)
#
# Доступные модели:
#   ./start_gpu.sh           # без vLLM (default)
#   ./start_gpu.sh --vllm    # Qwen2.5-7B + Lydia LoRA
#   ./start_gpu.sh --llama   # Llama-3.1-8B GPTQ
#   ./start_gpu.sh --deepseek # DeepSeek-V2-Lite или DeepSeek-LLM-7B
#
# Распределение памяти RTX 3060 (12GB):
#   vLLM:  50% = ~6GB (если запущена)
#   XTTS:  остаток ~5GB
#
# Порты:
#   8002:  Orchestrator (главный API)
#   11434: vLLM (OpenAI-compatible API, если запущена)

cd "$(dirname "$0")"

# Модель vLLM; пусто — vLLM не запускается
MODEL=""
# LoRA adapter path (symlink to /home/shaerware/qwen-finetune/qwen2.5-7b-lydia-lora)
ADAPTERS_DIR="$(dirname "$0")/finetune/adapters"
# The adapter activated in the admin panel (Обучение → адаптеры); served under the name «lydia»
ACTIVE_ADAPTER="$(cat "$ADAPTERS_DIR/.active" 2>/dev/null || true)"
LORA_PATH="$ADAPTERS_DIR/${ACTIVE_ADAPTER:-qwen2.5-7b-lydia-lora}/final"

# Парсинг аргументов
case "$1" in
    --vllm|--qwen)
        MODEL="qwen"
        ;;
    --llama)
        MODEL="llama"
        ;;
    --deepseek)
        MODEL="deepseek"
        ;;
    --help|-h)
        echo "Usage: $0 [--vllm|--llama|--deepseek]"
        echo ""
        echo "Models:"
        echo "  (default)   без vLLM"
        echo "  --vllm      Qwen2.5-7B-AWQ + Lydia LoRA"
        echo "  --llama     Llama-3.1-8B-Instruct GPTQ"
        echo "  --deepseek  DeepSeek-LLM-7B-Chat"
        exit 0
        ;;
esac

echo "=========================================="
echo "  AI Secretary System - GPU Mode"
echo "  RTX 3060 (12GB)"
echo "=========================================="
echo ""

case "$MODEL" in
    qwen)
        echo "  LLM: Qwen2.5-7B-AWQ + Lydia LoRA"
        echo "  LoRA: $LORA_PATH"
        ;;
    llama)
        echo "  LLM: Llama-3.1-8B-Instruct GPTQ"
        ;;
    deepseek)
        echo "  LLM: DeepSeek-LLM-7B-Chat"
        ;;
    *)
        echo "  vLLM: не запускается"
        ;;
esac

echo ""
echo "  Сервисы:"
echo "    - Orchestrator + XTTS: http://localhost:8002"
[ -n "$MODEL" ] && echo "    - vLLM: http://localhost:11434"
echo ""
echo "  GPU memory:"
[ -n "$MODEL" ] && echo "    - vLLM:  50% (~6GB)"
echo "    - XTTS:  ~5GB"
echo ""
echo "=========================================="

# Второй экземпляр удвоил бы ботов и XTTS на видеокарте. Код 0 — чтобы systemd не повторял запуск
if curl -s --noproxy '*' -m 5 http://localhost:8002/health > /dev/null 2>&1; then
    echo "Секретарь уже работает на :8002 — второй экземпляр не запускаю"
    exit 0
fi

# Создаём папку для логов
mkdir -p logs

# Функция для остановки всех процессов
cleanup() {
    echo ""
    echo "Остановка сервисов..."
    kill $VLLM_PID $ORCHESTRATOR_PID 2>/dev/null
    exit 0
}
trap cleanup SIGINT SIGTERM

# Устанавливаем GPU 0 (RTX 3060, единственная)
export CUDA_DEVICE_ORDER=PCI_BUS_ID
export CUDA_VISIBLE_DEVICES=0

# 1. Запуск vLLM (фоновый процесс) — только по флагу
VLLM_PID=""
if [ -n "$MODEL" ]; then
echo "[1/2] Запуск vLLM..."

case "$MODEL" in
    qwen)
        echo "      Модель: Qwen2.5-7B-AWQ + Lydia LoRA"
        echo "      Память GPU: 50%"

        # Проверка LoRA (не критично - работает и без)
        LORA_ARGS=""
        if [ -f "$LORA_PATH/adapter_config.json" ]; then
            echo "      LoRA: найден"
            LORA_ARGS="--enable-lora --lora-modules lydia=$LORA_PATH"
        else
            echo "      ⚠ LoRA adapter not found at $LORA_PATH"
            echo "      Running Qwen without LoRA..."
        fi

        (
            export CUDA_DEVICE_ORDER=PCI_BUS_ID
            export CUDA_VISIBLE_DEVICES=0
            source ~/vllm_env/venv/bin/activate
            vllm serve "Qwen/Qwen2.5-7B-Instruct-AWQ" \
                --gpu-memory-utilization 0.50 \
                --max-model-len 4096 \
                --dtype float16 \
                --max-num-seqs 32 \
                --port 11434 \
                --enforce-eager \
                --trust-remote-code \
                --enable-auto-tool-choice \
                --tool-call-parser hermes \
                $LORA_ARGS
        ) > logs/vllm.log 2>&1 &
        ;;

    llama)
        echo "      Модель: Llama-3.1-8B-Instruct GPTQ INT4"
        echo "      Память GPU: 50%"

        (
            export CUDA_DEVICE_ORDER=PCI_BUS_ID
            export CUDA_VISIBLE_DEVICES=0
            source ~/vllm_env/venv/bin/activate
            vllm serve "fbaldassarri/meta-llama_Llama-3.1-8B-Instruct-auto_gptq-int4-gs128-sym" \
                --gpu-memory-utilization 0.50 \
                --max-model-len 4096 \
                --quantization gptq \
                --dtype float16 \
                --max-num-seqs 32 \
                --port 11434 \
                --enforce-eager \
                --trust-remote-code \
                --enable-auto-tool-choice \
                --tool-call-parser llama3_json
        ) > logs/vllm.log 2>&1 &
        ;;

    deepseek)
        echo "      Модель: DeepSeek-LLM-7B-Chat"
        echo "      Память GPU: 50%"

        (
            export CUDA_DEVICE_ORDER=PCI_BUS_ID
            export CUDA_VISIBLE_DEVICES=0
            source ~/vllm_env/venv/bin/activate
            vllm serve "deepseek-ai/deepseek-llm-7b-chat" \
                --gpu-memory-utilization 0.50 \
                --max-model-len 4096 \
                --dtype float16 \
                --max-num-seqs 32 \
                --port 11434 \
                --enforce-eager \
                --trust-remote-code
        ) > logs/vllm.log 2>&1 &
        ;;
esac

VLLM_PID=$!
echo "      PID: $VLLM_PID, лог: logs/vllm.log"

# Ждём пока vLLM запустится
echo "      Ожидание запуска vLLM (может занять 30-90 сек)..."
for i in {1..120}; do
    if curl -s http://localhost:11434/health > /dev/null 2>&1; then
        echo "      ✓ vLLM готов!"
        break
    fi
    if ! kill -0 $VLLM_PID 2>/dev/null; then
        echo "      ✗ vLLM упал! Проверьте logs/vllm.log"
        tail -30 logs/vllm.log
        exit 1
    fi
    sleep 2
done

# Проверяем финальный статус vLLM
if ! curl -s http://localhost:11434/health > /dev/null 2>&1; then
    echo "      ⚠ vLLM не ответил за 240 сек, продолжаем..."
fi
else
    echo "[1/2] vLLM не запускается (нужна — ./start_gpu.sh --vllm или «Сервисы» в админке)"
fi

# 2. Запуск Orchestrator с XTTS (основной процесс)
echo ""
echo "[2/2] Запуск Orchestrator + XTTS..."
echo "      XTTS загрузится на оставшуюся память GPU"

export COQUI_TOS_AGREED=1
# Без vLLM остаётся LLM_BACKEND из .env
[ -n "$MODEL" ] && export LLM_BACKEND=vllm
export VLLM_API_URL=http://localhost:11434

# Передаём информацию о модели для правильного выбора имени
case "$MODEL" in
    qwen|"")  # "" — vLLM могут запустить позже из админки (start_qwen.sh)
        export VLLM_MODEL_NAME="lydia"  # LoRA adapter name
        ;;
    llama)
        export VLLM_MODEL_NAME=""  # Auto-detect
        ;;
    deepseek)
        export VLLM_MODEL_NAME=""  # Auto-detect
        ;;
esac

./venv/bin/python orchestrator.py > logs/orchestrator.log 2>&1 &
ORCHESTRATOR_PID=$!
echo "      PID: $ORCHESTRATOR_PID, лог: logs/orchestrator.log"

# Ждём пока orchestrator запустится
echo "      Ожидание запуска Orchestrator..."
for i in {1..60}; do
    if curl -s http://localhost:8002/health > /dev/null 2>&1; then
        echo "      ✓ Orchestrator готов!"
        break
    fi
    if ! kill -0 $ORCHESTRATOR_PID 2>/dev/null; then
        echo "      ✗ Orchestrator упал! Проверьте logs/orchestrator.log"
        tail -20 logs/orchestrator.log
        exit 1
    fi
    sleep 2
done

echo ""
echo "=========================================="
echo "  ✓ Все сервисы запущены!"
echo ""
case "$MODEL" in
    qwen)
        echo "  Модель: Qwen2.5-7B-AWQ + Lydia LoRA"
        ;;
    llama)
        echo "  Модель: Llama-3.1-8B-Instruct GPTQ"
        ;;
    deepseek)
        echo "  Модель: DeepSeek-LLM-7B-Chat"
        ;;
    *)
        echo "  vLLM: не запущена"
        ;;
esac
echo ""
echo "  Логи: tail -f logs/*.log"
echo "  Admin: http://localhost:8002/admin"
echo "  Ctrl+C для остановки"
echo "=========================================="

# Ждём только секретаря: остановка vLLM из админки не должна считаться сбоем службы
wait $ORCHESTRATOR_PID
