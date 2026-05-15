"""ChromaDB Manager — FastAPI backend + Web UI

รัน:
  uvicorn app:app --host 0.0.0.0 --port 8765 --reload

ENV vars:
  CHROMA_HOST, CHROMA_PORT, CHROMA_AUTH_TOKEN
  OLLAMA_HOST, OLLAMA_MODEL, OLLAMA_KEYAPI
"""
import os
import json
import uuid
from pathlib import Path
from typing import Optional, List, Dict, Any

import chromadb
from chromadb.config import Settings
import requests
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

# ── config ───────────────────────────────────────────────────────────
CHROMA_HOST   = os.getenv("CHROMA_HOST",       "localhost")
CHROMA_PORT   = int(os.getenv("CHROMA_PORT",   "8000"))
CHROMA_TOKEN  = os.getenv("CHROMA_AUTH_TOKEN", "your-secret-token-here")
OLLAMA_HOST   = os.getenv("OLLAMA_HOST",   "http://10.20.41.229:11434")
OLLAMA_MODEL  = os.getenv("OLLAMA_MODEL",  "bge-m3")
OLLAMA_KEYAPI = os.getenv("OLLAMA_KEYAPI", "")

BASE_DIR   = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
STATIC_DIR.mkdir(exist_ok=True)


# ── auto-download assets on startup ──────────────────────────────────
ASSETS = {
    "alpine.min.js": [
        "https://cdnjs.cloudflare.com/ajax/libs/alpinejs/3.13.3/cdn.min.js",
        "https://cdn.jsdelivr.net/npm/[email protected]/dist/cdn.min.js",
        "https://unpkg.com/[email protected]/dist/cdn.min.js",
    ],
    "tailwind.js": [
        "https://cdn.tailwindcss.com/3.4.0",
        "https://cdn.tailwindcss.com",
    ],
}

def download_assets():
    """ดาวน์โหลด Alpine.js + Tailwind ลง static/ ถ้ายังไม่มี"""
    for filename, urls in ASSETS.items():
        target = STATIC_DIR / filename
        if target.exists() and target.stat().st_size > 1000:
            print(f"  ✓ {filename} already cached ({target.stat().st_size:,} bytes)")
            continue

        for url in urls:
            try:
                print(f"  ↓ Downloading {filename} from {url[:60]}...")
                r = requests.get(url, timeout=20)
                r.raise_for_status()
                target.write_bytes(r.content)
                print(f"  ✓ Saved {filename} ({len(r.content):,} bytes)")
                break
            except Exception as e:
                print(f"  ✗ Failed: {e}")
        else:
            print(f"  ⚠️  ดาวน์โหลด {filename} ไม่สำเร็จ — โปรดดาวน์โหลดเองและวางไว้ที่ {target}")


# ── ChromaDB client ──────────────────────────────────────────────────
_client = None
def get_client():
    global _client
    if _client is None:
        _client = chromadb.HttpClient(
            host=CHROMA_HOST, port=CHROMA_PORT,
            settings=Settings(
                chroma_client_auth_provider="chromadb.auth.token_authn.TokenAuthClientProvider",
                chroma_client_auth_credentials=CHROMA_TOKEN,
            ),
        )
    return _client


# ── embed via Ollama ─────────────────────────────────────────────────
def embed(text: str) -> List[float]:
    headers = {"Content-Type": "application/json"}
    if OLLAMA_KEYAPI:
        headers["Authorization"] = f"Bearer {OLLAMA_KEYAPI}"
    resp = requests.post(
        f"{OLLAMA_HOST}/api/embeddings",
        headers=headers,
        json={"model": OLLAMA_MODEL, "prompt": text},
        timeout=60,
    )
    resp.raise_for_status()
    return resp.json()["embedding"]


# ── pydantic models ──────────────────────────────────────────────────
class CreateCollection(BaseModel):
    name: str
    metadata: Optional[Dict[str, Any]] = None

class AddDocument(BaseModel):
    document: str
    id: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

class UpdateDocument(BaseModel):
    document: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None

class SearchQuery(BaseModel):
    query: str
    n_results: int = 5
    where: Optional[Dict[str, Any]] = None


# ── app ──────────────────────────────────────────────────────────────
app = FastAPI(title="ChromaDB Manager")
app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

# serve /static
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.on_event("startup")
def startup():
    print("\n━━━ ChromaDB Manager starting ━━━")
    print("Downloading frontend assets...")
    download_assets()
    print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n")


@app.get("/api/health")
def health():
    try:
        return {"ok": True, "heartbeat": get_client().heartbeat()}
    except Exception as e:
        raise HTTPException(503, str(e))


@app.get("/api/config")
def get_config():
    return {
        "chroma_host":  CHROMA_HOST,
        "chroma_port":  CHROMA_PORT,
        "ollama_host":  OLLAMA_HOST,
        "ollama_model": OLLAMA_MODEL,
    }


# ── collections ──────────────────────────────────────────────────────
@app.get("/api/collections")
def list_collections():
    cols = get_client().list_collections()
    return [{"name": c.name, "id": str(c.id),
             "count": c.count(), "metadata": c.metadata} for c in cols]


@app.post("/api/collections")
def create_collection(body: CreateCollection):
    try:
        col = get_client().create_collection(name=body.name, metadata=body.metadata)
        return {"name": col.name, "id": str(col.id), "count": 0, "metadata": col.metadata}
    except Exception as e:
        raise HTTPException(400, str(e))


@app.delete("/api/collections/{name}")
def delete_collection(name: str):
    try:
        get_client().delete_collection(name)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(400, str(e))


# ── documents ────────────────────────────────────────────────────────
@app.get("/api/collections/{name}/documents")
def list_documents(name: str, offset: int = 0, limit: int = 20,
                   where: Optional[str] = None):
    try:
        col = get_client().get_collection(name)
        where_dict = json.loads(where) if where else None
        res = col.get(limit=limit, offset=offset, where=where_dict,
                      include=["documents", "metadatas"])
        return {"total": col.count(), "ids": res["ids"],
                "documents": res["documents"], "metadatas": res["metadatas"]}
    except Exception as e:
        raise HTTPException(400, str(e))


@app.get("/api/collections/{name}/documents/{doc_id}")
def get_document(name: str, doc_id: str):
    try:
        col = get_client().get_collection(name)
        res = col.get(ids=[doc_id], include=["documents", "metadatas", "embeddings"])
        if not res["ids"]:
            raise HTTPException(404, "Document not found")
        emb = res.get("embeddings")
        emb0 = emb[0] if emb is not None and len(emb) > 0 else None
        return {
            "id":                res["ids"][0],
            "document":          res["documents"][0],
            "metadata":          res["metadatas"][0],
            "embedding_dim":     len(emb0) if emb0 is not None else None,
            "embedding_preview": list(emb0[:8]) if emb0 is not None else None,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(400, str(e))


@app.post("/api/collections/{name}/documents")
def add_document(name: str, body: AddDocument):
    try:
        col = get_client().get_collection(name)
        doc_id = body.id or f"doc_{uuid.uuid4().hex[:12]}"
        emb = embed(body.document)
        col.add(ids=[doc_id], documents=[body.document],
                metadatas=[body.metadata or {"_added_by": "ui"}],
                embeddings=[emb])
        return {"id": doc_id, "ok": True}
    except Exception as e:
        raise HTTPException(400, str(e))


@app.put("/api/collections/{name}/documents/{doc_id}")
def update_document(name: str, doc_id: str, body: UpdateDocument):
    try:
        col = get_client().get_collection(name)
        kwargs = {"ids": [doc_id]}
        if body.document is not None:
            kwargs["documents"]  = [body.document]
            kwargs["embeddings"] = [embed(body.document)]
        if body.metadata is not None:
            kwargs["metadatas"] = [body.metadata]
        col.update(**kwargs)
        return {"ok": True}
    except Exception as e:
        raise HTTPException(400, str(e))


@app.delete("/api/collections/{name}/documents/{doc_id}")
def delete_document(name: str, doc_id: str):
    try:
        get_client().get_collection(name).delete(ids=[doc_id])
        return {"ok": True}
    except Exception as e:
        raise HTTPException(400, str(e))


# ── search ───────────────────────────────────────────────────────────
@app.post("/api/collections/{name}/search")
def search(name: str, body: SearchQuery):
    try:
        col = get_client().get_collection(name)
        if col.count() == 0:
            return {"ids": [], "documents": [], "metadatas": [], "distances": []}
        query_vec = embed(body.query)
        res = col.query(
            query_embeddings=[query_vec],
            n_results=min(body.n_results, col.count()),
            where=body.where,
            include=["documents", "metadatas", "distances"],
        )
        return {"ids": res["ids"][0], "documents": res["documents"][0],
                "metadatas": res["metadatas"][0], "distances": res["distances"][0]}
    except Exception as e:
        raise HTTPException(400, str(e))


# ── stats ────────────────────────────────────────────────────────────
@app.get("/api/collections/{name}/stats")
def stats(name: str):
    try:
        col = get_client().get_collection(name)
        all_meta = col.get(include=["metadatas"])
        metas = all_meta.get("metadatas") or []
        total = len(metas)
        key_count: Dict[str, int] = {}
        for m in metas:
            if m:
                for k in m.keys():
                    key_count[k] = key_count.get(k, 0) + 1
        return {
            "count": col.count(),
            "metadata_keys": [
                {"key": k, "coverage": n,
                 "percentage": (n / total * 100) if total else 0}
                for k, n in sorted(key_count.items(), key=lambda x: -x[1])
            ],
        }
    except Exception as e:
        raise HTTPException(400, str(e))


# ── serve frontend ───────────────────────────────────────────────────
@app.get("/")
def index():
    return FileResponse(BASE_DIR / "index.html")