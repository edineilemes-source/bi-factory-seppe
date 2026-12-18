"""Safe JSON-backed catalog operations for React migration.
Existing registry, folders and dashboard files are preserved. Writes are atomic.
"""
import json
import os
import tempfile
import re
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = ROOT / "storage/information_products/folders.json"
REGISTRY = ROOT / "storage/information_products/registry.json"
COMPONENTS = ROOT / "storage/information_products/shared_components.json"
PRODUCT_FILES = ROOT / "storage/dashboard_projects/products"
TYPES = {"Painel", "Relatório", "PDF", "Site", "Portal", "Outro"}

def read(path):
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Formato de catálogo incompatível")
    return data

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix=".catalog-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(value, out, ensure_ascii=False, indent=2)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def required(data, key):
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Campo obrigatório: {key}")
    return value.strip()

def create_folder(data):
    name = required(data, "name")
    parent = data.get("parent_id") or None
    folders = read(FOLDERS)
    if parent and not any(str(f.get("id")) == str(parent) for f in folders):
        raise ValueError("Pasta pai inexistente")
    item = {"id": str(uuid.uuid4()), "name": name, "parent_id": parent}
    folders.append(item)
    write(FOLDERS, folders)
    return item

def create_product(data):
    name = required(data, "name")
    kind = required(data, "type")
    if kind not in TYPES:
        raise ValueError("Tipo de produto não suportado")
    folder = data.get("folder_id") or None
    if folder and not any(str(f.get("id")) == str(folder) for f in read(FOLDERS)):
        raise ValueError("Pasta inexistente")
    products = read(REGISTRY)
    pid = str(uuid.uuid4())
    item = {"id": pid, "name": name, "type": kind, "folder_id": folder,
            "code": "PRD-" + uuid.uuid4().hex[:10].upper(), "description": str(data.get("description") or "").strip(),
            "status": "Rascunho", "technical_owner": str(data.get("technical_owner") or "").strip(),
            "project": str(data.get("project") or "").strip()}
    cube_ref = str(data.get("cube_ref") or "").strip()
    if cube_ref:
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]{2,90}/cub-[a-f0-9]{12}", cube_ref):
            raise ValueError("Fonte de dados (cubo) inválida")
        item["cube_ref"] = cube_ref
    products.append(item)
    write(REGISTRY, products)
    return item

def create_component(data):
    name = required(data, "name")
    kind = required(data, "type")
    library = read(COMPONENTS)
    item = {"id": str(uuid.uuid4()), "name": name, "type": kind, "status": "Rascunho",
            "version": 1, "content": data.get("content") if isinstance(data.get("content"), dict) else {}}
    library.append(item)
    write(COMPONENTS, library)
    return item

def attach_component(data):
    product_id = required(data, "product_id")
    component_id = required(data, "component_id")
    if not any(str(p.get("id")) == product_id for p in read(REGISTRY)):
        raise ValueError("Produto não cadastrado")
    component = next((c for c in read(COMPONENTS) if c.get("id") == component_id), None)
    if not component:
        raise ValueError("Componente não encontrado na biblioteca")
    path = PRODUCT_FILES / (product_id + ".json")
    if path.exists():
        doc = json.loads(path.read_text(encoding="utf-8"))
    else:
        doc = {"id": product_id, "pages": [{"name": "Página 1", "components": []}]}
    pages = doc.setdefault("pages", [])
    if not pages:
        pages.append({"name": "Página 1", "components": []})
    if any(c.get("library_component_id") == component_id for page in pages for c in page.get("components", []) if isinstance(c, dict)):
        raise ValueError("Componente já vinculado a este produto")
    pages[0].setdefault("components", []).append({
        "id": str(uuid.uuid4()), "library_component_id": component_id,
        "library_version": component["version"], "type": component["type"], "title": component["name"]
    })
    path.parent.mkdir(parents=True, exist_ok=True)
    write_object(path, doc)
    return {"product_id": product_id, "component_id": component_id}

def write_object(path, doc):
    fd, name = tempfile.mkstemp(prefix=".dashboard-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(doc, out, ensure_ascii=False, indent=2)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)

def update_component(data):
    component_id = required(data, "id")
    library = read(COMPONENTS)
    item = next((c for c in library if c.get("id") == component_id), None)
    if item is None:
        raise ValueError("Componente inexistente")
    if item.get("status") == "Aprovado":
        raise ValueError("Componentes aprovados exigem fluxo de revisão antes de alterar")
    content = data.get("content")
    if not isinstance(content, dict):
        raise ValueError("Conteúdo do gráfico inválido")
    item["content"] = content
    item["version"] = int(item.get("version", 1)) + 1
    write(COMPONENTS, library)
    return item


def save_canvas(data):
    product_id = required(data, "product_id")
    if not any(str(p.get("id")) == product_id for p in read(REGISTRY)):
        raise ValueError("Produto não cadastrado")
    items = data.get("items")
    if not isinstance(items, list) or len(items) > 200:
        raise ValueError("Lista de objetos inválida")
    path = PRODUCT_FILES / (product_id + ".json")
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"id": product_id, "pages": [{"name": "Página 1", "components": []}]}
    doc["studio_items"] = items
    doc["draft_status"] = "Rascunho"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_object(path, doc)
    return {"product_id": product_id, "count": len(items)}

def save_free_canvas(data):
    product_id = required(data, "product_id")
    if not any(str(p.get("id")) == product_id for p in read(REGISTRY)):
        raise ValueError("Produto não cadastrado")
    canvas = data.get("canvas")
    if not isinstance(canvas, dict) or not isinstance(canvas.get("objects"), list) or len(canvas["objects"]) > 200:
        raise ValueError("Canvas inválido")
    page = data.get("page")
    if not isinstance(page, dict):
        raise ValueError("Página inválida")
    charts = data.get("chartConfigs", {})
    if not isinstance(charts, dict):
        raise ValueError("Configurações de gráficos inválidas")
    path = PRODUCT_FILES / (product_id + ".json")
    doc = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {"id": product_id, "pages": [{"name": "Página 1", "components": []}]}
    doc["free_canvas"] = {"version": 1, "canvas": canvas, "page": page, "chartConfigs": charts}
    doc["draft_status"] = "Rascunho"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_object(path, doc)
    return {"product_id": product_id, "count": len(canvas["objects"])}

def delete_product(data):
    product_id = required(data, "product_id")
    products = read(REGISTRY)
    if not any(str(p.get("id")) == product_id for p in products):
        raise ValueError("Produto não cadastrado ou protegido")
    if data.get("confirm") != product_id:
        raise ValueError("Confirmação de exclusão inválida")
    path = PRODUCT_FILES / (product_id + ".json")
    # Remove somente o produto identificado, nunca pastas ou publicações legadas.
    if path.exists():
        path.unlink()
    write(REGISTRY, [p for p in products if str(p.get("id")) != product_id])
    return {"product_id": product_id, "deleted": True}

OPERATIONS = {"delete-product": delete_product, "save-free-canvas": save_free_canvas, "update-component": update_component, "save-canvas": save_canvas, "folder": create_folder, "product": create_product, "component": create_component, "attach": attach_component}
