"""Wiki RAG management router — stats, search, knowledge base CRUD, collections."""

import logging
import re
import unicodedata
from itertools import zip_longest
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel

from app.dependencies import get_container
from auth_manager import User, require_permission, workspace_context
from modules.knowledge.access import (
    CollectionScope,
    scope_for,
    visible_collection_ids,
    visible_collections,
)
from modules.knowledge.service import knowledge_collection_service, knowledge_doc_service
from modules.monitoring.service import audit_service


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin/wiki-rag", tags=["wiki-rag"])

WIKI_DIR = Path("wiki-pages")


# ---- Pydantic models ----


class WikiSearchRequest(BaseModel):
    query: str
    top_k: int = 3
    max_chars: int = 1500
    collection_id: int | None = None


class DocumentUpdateRequest(BaseModel):
    title: str | None = None
    content: str | None = None


class CollectionCreateRequest(BaseModel):
    name: str
    slug: str | None = None
    description: str | None = None
    enabled: bool = True
    # Wiki managers only: None = shared. Everyone else always creates a private one.
    owner_id: int | None = None


class CollectionUpdateRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    enabled: bool | None = None
    # Wiki managers only; send null to make the collection shared.
    owner_id: int | None = None


# ---- Helpers ----


async def _collection_for(
    collection_id: int, user: User, *, modify: bool = False
) -> tuple[dict, CollectionScope]:
    """Collection visible to ``user`` or 404; with ``modify``, 403 unless they may change it."""
    _owner_id, ws_id = workspace_context(user, "wiki")
    scope = await scope_for(user)
    collection = await knowledge_collection_service.get_by_id(collection_id, workspace_id=ws_id)
    if not collection or not scope.sees(collection.get("owner_id")):
        raise HTTPException(status_code=404, detail="Коллекция не найдена")
    if modify and not scope.can_modify(collection.get("owner_id")):
        raise HTTPException(
            status_code=403, detail="Общую коллекцию может менять только администратор"
        )
    return collection, scope


async def _check_document_access(doc: dict, user: User, *, modify: bool = False) -> None:
    """A document is visible/changeable exactly when its collection is.

    Documents outside any collection live in the shared wiki-pages/ — managers only change them.
    """
    cid = doc.get("collection_id")
    if cid is None:
        if modify and not (await scope_for(user)).all:
            raise HTTPException(
                status_code=403, detail="Общую коллекцию может менять только администратор"
            )
        return
    try:
        await _collection_for(cid, user, modify=modify)
    except HTTPException as e:
        if e.status_code == 404:
            raise HTTPException(status_code=404, detail="Документ не найден") from None
        raise


def _slugify(text: str) -> str:
    """Generate a URL-safe slug from text."""
    # Transliterate Cyrillic
    translit_map = {
        "а": "a",
        "б": "b",
        "в": "v",
        "г": "g",
        "д": "d",
        "е": "e",
        "ё": "yo",
        "ж": "zh",
        "з": "z",
        "и": "i",
        "й": "y",
        "к": "k",
        "л": "l",
        "м": "m",
        "н": "n",
        "о": "o",
        "п": "p",
        "р": "r",
        "с": "s",
        "т": "t",
        "у": "u",
        "ф": "f",
        "х": "kh",
        "ц": "ts",
        "ч": "ch",
        "ш": "sh",
        "щ": "shch",
        "ъ": "",
        "ы": "y",
        "ь": "",
        "э": "e",
        "ю": "yu",
        "я": "ya",
    }
    text = text.lower()
    result = []
    for ch in text:
        if ch in translit_map:
            result.append(translit_map[ch])
        else:
            result.append(ch)
    text = "".join(result)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[-\s]+", "-", text).strip("-")
    return text or "collection"


async def _get_default_collection_id() -> Optional[int]:
    """Get the default collection ID, creating it if needed."""
    default = await knowledge_collection_service.ensure_default_exists()
    return default["id"]


async def _sync_disk_to_db() -> int:
    """Sync wiki-pages/*.md files to knowledge_documents DB table.

    Creates records for files on disk that don't have DB entries yet.
    Assigns synced docs to the default collection.
    Returns number of newly synced records.
    """
    if not WIKI_DIR.exists():
        return 0

    default_collection_id = await _get_default_collection_id()

    synced = 0
    for md_file in sorted(WIKI_DIR.glob("*.md")):
        if md_file.name.startswith("_"):
            continue
        existing = await knowledge_doc_service.get_by_filename(md_file.name)
        if existing:
            continue

        # Count sections (## and ### headers)
        try:
            content = md_file.read_text(encoding="utf-8")
        except Exception:
            continue

        sections = len(re.findall(r"^#{2,3}\s+.+$", content, re.MULTILINE))
        title = md_file.stem.replace("-", " ").replace("_", " ")

        # Try to extract title from first # header
        first_header = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
        if first_header:
            title = first_header.group(1).strip()

        await knowledge_doc_service.create(
            filename=md_file.name,
            title=title,
            source_type="wiki",
            file_size_bytes=md_file.stat().st_size,
            section_count=sections,
            collection_id=default_collection_id,
        )
        synced += 1

    return synced


def _get_wiki_rag():
    """Get wiki RAG service from container."""
    container = get_container()
    return container.wiki_rag_service


async def _get_collection_dir(collection_id: int | None) -> Path:
    """Get the base directory for a collection's files.

    Returns the collection's base_dir if set, otherwise WIKI_DIR.
    """
    if collection_id is not None:
        col = await knowledge_collection_service.get_by_id(collection_id)
        if col and col.get("base_dir"):
            return Path(col["base_dir"])
    return WIKI_DIR


# ---- Collection Endpoints ----


@router.get("/collections")
async def list_collections(user: User = Depends(require_permission("wiki", "view"))):
    """List knowledge collections the user can see (shared + own; managers see all)."""
    _owner_id, ws_id = workspace_context(user, "wiki")
    scope = await scope_for(user)
    collections = await knowledge_collection_service.get_all(workspace_id=ws_id)
    return {"collections": [c for c in collections if scope.sees(c.get("owner_id"))]}


@router.post("/collections")
async def create_collection(
    request: CollectionCreateRequest,
    user: User = Depends(require_permission("wiki", "edit")),
):
    """Create a new knowledge collection."""
    _owner_id, ws_id = workspace_context(user, "wiki")
    slug = request.slug or _slugify(request.name)

    # Check for duplicate slug
    existing = await knowledge_collection_service.get_by_slug(slug)
    if existing:
        raise HTTPException(status_code=409, detail=f"Коллекция со slug '{slug}' уже существует")

    # Check for duplicate name
    existing_name = await knowledge_collection_service.get_by_slug(slug)
    if existing_name:
        raise HTTPException(
            status_code=409, detail=f"Коллекция с именем '{request.name}' уже существует"
        )

    scope = await scope_for(user)
    owner_id = request.owner_id if scope.all else user.id

    collection = await knowledge_collection_service.create(
        name=request.name,
        slug=slug,
        description=request.description,
        enabled=request.enabled,
        workspace_id=ws_id,
        owner_id=owner_id,
    )

    await audit_service.log(
        action="create",
        resource="knowledge_collection",
        resource_id=slug,
        user_id=user.username,
        details={"name": request.name},
    )

    return {"status": "ok", "collection": collection}


@router.get("/collections/{collection_id}")
async def get_collection(
    collection_id: int, user: User = Depends(require_permission("wiki", "view"))
):
    """Get a single knowledge collection."""
    collection, _scope = await _collection_for(collection_id, user)
    return {"collection": collection}


@router.put("/collections/{collection_id}")
async def update_collection(
    collection_id: int,
    request: CollectionUpdateRequest,
    user: User = Depends(require_permission("wiki", "edit")),
):
    """Update a knowledge collection. Only wiki managers may change its owner."""
    _collection, scope = await _collection_for(collection_id, user, modify=True)

    owner_kwargs = {}
    if "owner_id" in request.model_fields_set:
        if not scope.all:
            raise HTTPException(
                status_code=403, detail="Владельца коллекции меняет только администратор"
            )
        owner_kwargs["owner_id"] = request.owner_id

    updated = await knowledge_collection_service.update(
        collection_id,
        name=request.name,
        description=request.description,
        enabled=request.enabled,
        **owner_kwargs,
    )

    await audit_service.log(
        action="update",
        resource="knowledge_collection",
        resource_id=str(collection_id),
        user_id=user.username,
    )

    return {"status": "ok", "collection": updated}


@router.delete("/collections/{collection_id}")
async def delete_collection(
    collection_id: int,
    user: User = Depends(require_permission("wiki", "edit")),
):
    """Delete a knowledge collection. Cannot delete 'default'."""
    from modules.procurement.catalogs import is_catalog_collection

    collection, _scope = await _collection_for(collection_id, user, modify=True)

    if collection["slug"] == "default":
        raise HTTPException(status_code=400, detail="Нельзя удалить коллекцию по умолчанию")
    if is_catalog_collection(collection_id):
        raise HTTPException(
            status_code=409, detail="Это загруженный каталог: удалите его в «CRM → Каталог»"
        )

    # Unload collection index
    wiki_rag = _get_wiki_rag()
    if wiki_rag:
        wiki_rag.unload_collection(collection_id)

    await knowledge_collection_service.delete(collection_id)

    await audit_service.log(
        action="delete",
        resource="knowledge_collection",
        resource_id=collection["name"],
        user_id=user.username,
    )

    return {"status": "ok", "deleted": collection["name"]}


@router.post("/collections/{collection_id}/reload")
async def reload_collection_index(
    collection_id: int,
    user: User = Depends(require_permission("wiki", "manage")),
):
    """Re-index a specific collection."""
    wiki_rag = _get_wiki_rag()
    if not wiki_rag:
        raise HTTPException(status_code=503, detail="Wiki RAG сервис не инициализирован")

    _owner_id, ws_id = workspace_context(user, "wiki")
    collection = await knowledge_collection_service.get_by_id(collection_id, workspace_id=ws_id)
    if not collection:
        raise HTTPException(status_code=404, detail="Коллекция не найдена")

    filenames = await knowledge_collection_service.get_document_filenames(collection_id)
    collection_dir = await _get_collection_dir(collection_id)
    if filenames:
        idx = wiki_rag.reload_collection(collection_id, filenames, collection_dir)
        result = {
            "sections_indexed": idx.total_docs,
            "files_indexed": idx.files_indexed,
        }
    else:
        wiki_rag.unload_collection(collection_id)
        result = {"sections_indexed": 0, "files_indexed": 0}

    await audit_service.log(
        action="reload",
        resource="knowledge_collection",
        resource_id=str(collection_id),
        user_id=user.username,
        details=result,
    )

    return {"status": "ok", **result}


@router.post("/project-kb/sync")
async def sync_project_kb_now(user: User = Depends(require_permission("wiki", "manage"))):
    """Rebuild the wiki and «Секретарь24» collections from the repository right now."""
    from modules.knowledge.project_kb_service import project_kb_service

    result = await project_kb_service.sync()
    await audit_service.log(
        action="sync", resource="project_kb", user_id=user.username, details=result
    )
    return result


# ---- Existing Endpoints (updated for collection_id) ----


@router.get("/stats")
async def wiki_rag_stats(user: User = Depends(require_permission("wiki", "view"))):
    """Get Wiki RAG index statistics and source file list."""
    wiki_rag = _get_wiki_rag()
    if not wiki_rag:
        return {
            "stats": {
                "sections_indexed": 0,
                "files_indexed": 0,
                "unique_tokens": 0,
                "available": False,
            },
            "source_files": [],
        }

    return {
        "stats": wiki_rag.stats,
        "source_files": wiki_rag.list_source_files(),
    }


@router.post("/reload")
async def wiki_rag_reload(user: User = Depends(require_permission("wiki", "manage"))):
    """Re-index wiki-pages/ directory."""
    wiki_rag = _get_wiki_rag()
    if not wiki_rag:
        raise HTTPException(status_code=503, detail="Wiki RAG сервис не инициализирован")

    result = wiki_rag.reload(WIKI_DIR)

    await audit_service.log(
        action="reload",
        resource="wiki_rag",
        user_id=user.username,
        details=result,
    )

    return {"status": "ok", **result}


@router.post("/reindex-embeddings")
async def wiki_rag_reindex_embeddings(user: User = Depends(require_permission("wiki", "manage"))):
    """Forget all embedding vectors; the background task rebuilds them (starts within 10 min)."""
    wiki_rag = _get_wiki_rag()
    if not wiki_rag:
        raise HTTPException(status_code=503, detail="Wiki RAG сервис не инициализирован")

    result = wiki_rag.reindex_embeddings()

    await audit_service.log(
        action="reindex_embeddings",
        resource="wiki_rag",
        user_id=user.username,
        details=result,
    )

    return {"status": "ok", **result}


async def _search_own_first(wiki_rag, query: str, top_k: int, scope: CollectionScope) -> list[dict]:
    """Search what ``scope`` sees: the user's own collections first, then the shared ones.

    There are dozens of shared collections (codes, news), so on equal terms they push the
    user's own materials out of a short list. Up to 2/5 of the list still goes to shared hits:
    own collections nearly always match something weakly, and a legal question must reach the
    codes. Slots one side can't fill go to the other. Every hit names its collection, so the
    caller can repeat the search inside it with ``collection_id``.
    """
    collections = await visible_collections(scope)
    own_ids = [c["id"] for c in collections if c.get("owner_id") is not None]
    shared_ids = [c["id"] for c in collections if c.get("owner_id") is None]
    # Own collections take turns, or the largest one (the catalog) would fill every slot.
    per_own = [await wiki_rag.search_multi_async(query, [cid], top_k) for cid in own_ids]
    per_own = sorted(filter(None, per_own), key=lambda hits: hits[0]["score"], reverse=True)
    own = [hit for turn in zip_longest(*per_own) for hit in turn if hit][:top_k]
    shared = await wiki_rag.search_multi_async(query, shared_ids, top_k)

    shared_slots = min(len(shared), max(top_k * 2 // 5, top_k - len(own)))
    hits = own[: top_k - shared_slots] + shared[:shared_slots]

    by_group = {c.get("slug") or str(c["id"]): c for c in collections}
    results = []
    for hit in hits:
        result = {k: v for k, v in hit.items() if k not in ("_score_norm", "group")}
        if collection := by_group.get(hit.get("group")):
            result["collection_id"] = collection["id"]
            result["collection_name"] = collection.get("name")
        results.append(result)
    return results


@router.post("/search")
async def wiki_rag_search(
    request: WikiSearchRequest,
    user: User = Depends(require_permission("wiki", "view")),
):
    """Test search: query → scored results. Uses all available engines including vector search.

    Without ``collection_id`` a wiki manager searches the global index; anyone else searches
    the collections they can see, their own ones first (``_search_own_first``).
    """
    wiki_rag = _get_wiki_rag()
    if not wiki_rag:
        return {"results": [], "query": request.query}

    async def _search(collection_id: Optional[int]) -> list[dict]:
        if wiki_rag.vector_search_available:
            return await wiki_rag.search_async(
                request.query, top_k=request.top_k, collection_id=collection_id
            )
        return wiki_rag.search(request.query, top_k=request.top_k, collection_id=collection_id)

    if request.collection_id is not None:
        await _collection_for(request.collection_id, user)
        return {"results": await _search(request.collection_id), "query": request.query}

    scope = await scope_for(user)
    if scope.all:
        return {"results": await _search(None), "query": request.query}

    return {
        "results": await _search_own_first(wiki_rag, request.query, request.top_k, scope),
        "query": request.query,
    }


@router.get("/documents")
async def list_documents(
    collection_id: Optional[int] = Query(None),
    user: User = Depends(require_permission("wiki", "view")),
):
    """List knowledge base documents. Optionally filter by collection_id."""
    _owner_id, ws_id = workspace_context(user, "wiki")
    synced = await _sync_disk_to_db()

    if collection_id is not None:
        await _collection_for(collection_id, user)
        documents = await knowledge_doc_service.get_by_collection(collection_id, workspace_id=ws_id)
    else:
        documents = await knowledge_doc_service.get_all(workspace_id=ws_id)
        scope = await scope_for(user)
        if not scope.all:
            visible = set(await visible_collection_ids(scope, enabled_only=False))
            documents = [
                d
                for d in documents
                if d.get("collection_id") is None or d.get("collection_id") in visible
            ]

    return {"documents": documents, "synced": synced}


@router.post("/documents/upload")
async def upload_document(
    file: UploadFile,
    collection_id: Optional[int] = Form(None),
    user: User = Depends(require_permission("wiki", "edit")),
):
    """Upload .md or .txt file to wiki-pages/ and register in DB."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="Имя файла не указано")

    # Validate extension
    suffix = Path(file.filename).suffix.lower()
    if suffix not in (".md", ".txt"):
        raise HTTPException(status_code=400, detail="Допустимые форматы: .md, .txt")

    # Ensure .md extension for storage
    filename = file.filename if suffix == ".md" else Path(file.filename).stem + ".md"

    # Check duplicate
    existing = await knowledge_doc_service.get_by_filename(filename)
    if existing:
        raise HTTPException(status_code=409, detail=f"Файл {filename} уже существует")

    # Default to default collection if not specified
    if collection_id is None:
        collection_id = await _get_default_collection_id()
    if collection_id is not None:
        await _collection_for(collection_id, user, modify=True)

    # Read content
    content_bytes = await file.read()
    content = content_bytes.decode("utf-8")

    # Write to collection directory
    upload_dir = await _get_collection_dir(collection_id)
    upload_dir.mkdir(parents=True, exist_ok=True)
    target = upload_dir / filename
    target.write_text(content, encoding="utf-8")

    # Count sections
    sections = len(re.findall(r"^#{2,3}\s+.+$", content, re.MULTILINE))

    # Extract title
    title = Path(filename).stem.replace("-", " ").replace("_", " ")
    first_header = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
    if first_header:
        title = first_header.group(1).strip()

    # Create DB record
    owner_id, ws_id = workspace_context(user, "wiki")
    doc = await knowledge_doc_service.create(
        filename=filename,
        title=title,
        source_type="manual",
        file_size_bytes=len(content_bytes),
        section_count=sections,
        owner_id=owner_id,
        collection_id=collection_id,
        workspace_id=ws_id,
    )

    # Re-index global + collection
    wiki_rag = _get_wiki_rag()
    if wiki_rag:
        wiki_rag.reload(WIKI_DIR)
        if collection_id:
            col_dir = await _get_collection_dir(collection_id)
            filenames = await knowledge_collection_service.get_document_filenames(collection_id)
            if filenames:
                wiki_rag.reload_collection(collection_id, filenames, col_dir)

    await audit_service.log(
        action="upload",
        resource="wiki_rag_document",
        resource_id=filename,
        user_id=user.username,
        details={"size": len(content_bytes), "sections": sections},
    )

    return {"status": "ok", "document": doc}


@router.post("/documents/bulk-upload")
async def bulk_upload_documents(
    files: list[UploadFile],
    collection_id: Optional[int] = Form(None),
    user: User = Depends(require_permission("wiki", "edit")),
):
    """Upload multiple .md/.txt files at once. Reloads index only once at the end."""
    if collection_id is None:
        collection_id = await _get_default_collection_id()
    if collection_id is not None:
        await _collection_for(collection_id, user, modify=True)

    upload_dir = await _get_collection_dir(collection_id)
    upload_dir.mkdir(parents=True, exist_ok=True)

    owner_id, ws_id = workspace_context(user, "wiki")
    results = {"uploaded": 0, "skipped": 0, "errors": []}

    for file in files:
        if not file.filename:
            continue

        suffix = Path(file.filename).suffix.lower()
        if suffix not in (".md", ".txt"):
            results["errors"].append(f"{file.filename}: неподдерживаемый формат")
            continue

        filename = file.filename if suffix == ".md" else Path(file.filename).stem + ".md"

        # Skip duplicates
        existing = await knowledge_doc_service.get_by_filename(filename)
        if existing:
            results["skipped"] += 1
            continue

        try:
            content_bytes = await file.read()
            content = content_bytes.decode("utf-8")

            target = upload_dir / filename
            target.write_text(content, encoding="utf-8")

            sections = len(re.findall(r"^#{2,3}\s+.+$", content, re.MULTILINE))
            title = Path(filename).stem.replace("-", " ").replace("_", " ")
            first_header = re.search(r"^#\s+(.+)$", content, re.MULTILINE)
            if first_header:
                title = first_header.group(1).strip()

            await knowledge_doc_service.create(
                filename=filename,
                title=title,
                source_type="import",
                file_size_bytes=len(content_bytes),
                section_count=sections,
                owner_id=owner_id,
                collection_id=collection_id,
                workspace_id=ws_id,
            )
            results["uploaded"] += 1
        except Exception as e:
            results["errors"].append(f"{filename}: {e}")

    # Single reload at the end
    if results["uploaded"] > 0:
        wiki_rag = _get_wiki_rag()
        if wiki_rag:
            wiki_rag.reload(WIKI_DIR)
            col_dir = await _get_collection_dir(collection_id)
            filenames = await knowledge_collection_service.get_document_filenames(collection_id)
            if filenames:
                wiki_rag.reload_collection(collection_id, filenames, col_dir)

    await audit_service.log(
        action="bulk_upload",
        resource="wiki_rag_document",
        resource_id=str(collection_id),
        user_id=user.username,
        details={"uploaded": results["uploaded"], "skipped": results["skipped"]},
    )

    return {"status": "ok", "results": results}


@router.get("/documents/{doc_id}")
async def get_document(doc_id: int, user: User = Depends(require_permission("wiki", "view"))):
    """Get document metadata + content preview."""
    _owner_id, ws_id = workspace_context(user, "wiki")
    doc = await knowledge_doc_service.get_by_id(doc_id, workspace_id=ws_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден")
    await _check_document_access(doc, user)

    # Read content preview from disk
    content_preview = ""
    doc_dir = await _get_collection_dir(doc.get("collection_id"))
    file_path = doc_dir / doc["filename"]
    if file_path.exists():
        try:
            full_content = file_path.read_text(encoding="utf-8")
            content_preview = full_content
        except Exception:
            pass

    return {"document": doc, "content_preview": content_preview}


@router.put("/documents/{doc_id}")
async def update_document(
    doc_id: int,
    request: DocumentUpdateRequest,
    user: User = Depends(require_permission("wiki", "edit")),
):
    """Update document title and/or content."""
    _owner_id, ws_id = workspace_context(user, "wiki")
    doc = await knowledge_doc_service.get_by_id(doc_id, workspace_id=ws_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден")
    await _check_document_access(doc, user, modify=True)

    # Update file content if provided
    if request.content is not None:
        doc_dir = await _get_collection_dir(doc.get("collection_id"))
        file_path = doc_dir / doc["filename"]
        file_path.write_text(request.content, encoding="utf-8")

        sections = len(re.findall(r"^#{2,3}\s+.+$", request.content, re.MULTILINE))
        await knowledge_doc_service.update(
            doc_id,
            title=request.title,
            file_size_bytes=len(request.content.encode("utf-8")),
            section_count=sections,
        )

        # Re-index after content change
        wiki_rag = _get_wiki_rag()
        if wiki_rag:
            wiki_rag.reload(WIKI_DIR)
            # Reload collection index if document belongs to one
            cid = doc.get("collection_id")
            if cid:
                col_dir = await _get_collection_dir(cid)
                filenames = await knowledge_collection_service.get_document_filenames(cid)
                if filenames:
                    wiki_rag.reload_collection(cid, filenames, col_dir)
    elif request.title is not None:
        await knowledge_doc_service.update(doc_id, title=request.title)

    updated_doc = await knowledge_doc_service.get_by_id(doc_id)

    await audit_service.log(
        action="update",
        resource="wiki_rag_document",
        resource_id=str(doc_id),
        user_id=user.username,
    )

    return {"status": "ok", "document": updated_doc}


@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: int, user: User = Depends(require_permission("wiki", "edit"))):
    """Delete document from disk and DB, re-index."""
    _owner_id, ws_id = workspace_context(user, "wiki")
    doc = await knowledge_doc_service.get_by_id(doc_id, workspace_id=ws_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден")
    await _check_document_access(doc, user, modify=True)

    collection_id = doc.get("collection_id")
    doc_dir = await _get_collection_dir(collection_id)

    # Delete file from disk
    file_path = doc_dir / doc["filename"]
    if file_path.exists():
        file_path.unlink()

    # Delete DB record
    await knowledge_doc_service.delete(doc_id)

    # Re-index global + collection
    wiki_rag = _get_wiki_rag()
    if wiki_rag:
        wiki_rag.reload(WIKI_DIR)
        if collection_id:
            filenames = await knowledge_collection_service.get_document_filenames(collection_id)
            if filenames:
                wiki_rag.reload_collection(collection_id, filenames, doc_dir)
            else:
                wiki_rag.unload_collection(collection_id)

    await audit_service.log(
        action="delete",
        resource="wiki_rag_document",
        resource_id=doc["filename"],
        user_id=user.username,
    )

    return {"status": "ok", "deleted": doc["filename"]}


# ---- Vector Search Endpoints ----


@router.get("/vector-search/status")
async def vector_search_status(user: User = Depends(require_permission("wiki", "view"))):
    """Get Vector Search microservice status."""
    container = get_container()
    vs_client = container.vector_search_client
    if not vs_client:
        return {"available": False, "message": "Vector Search not configured"}

    health = await vs_client.health()
    if not health:
        return {"available": False, "message": "Vector Search service unavailable"}

    return {
        "available": True,
        "url": vs_client.base_url,
        "health": health,
    }


@router.post("/vector-search/sync")
async def vector_search_sync(user: User = Depends(require_permission("wiki", "manage"))):
    """Manually trigger full sync of all sections to Vector Search."""
    container = get_container()
    vs_client = container.vector_search_client
    wiki_rag = container.wiki_rag_service

    if not vs_client:
        raise HTTPException(status_code=503, detail="Vector Search не настроен")
    if not wiki_rag:
        raise HTTPException(status_code=503, detail="Wiki RAG сервис не инициализирован")

    from modules.knowledge.tasks import sync_vector_search

    await sync_vector_search(wiki_rag, vs_client)

    await audit_service.log(
        action="sync",
        resource="vector_search",
        user_id=user.username,
    )

    return {"status": "ok", "message": "Vector Search sync completed"}
