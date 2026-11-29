"""Swagger UI and live OpenAPI spec serving routes."""

from __future__ import annotations

from pathlib import Path

from flask import Blueprint, Response, current_app, redirect

from app.errors.exceptions import not_found

docs_bp = Blueprint("docs", __name__)

_SWAGGER_HTML = """<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <title>MNP - Movie Navigator Promax API | Swagger UI</title>
  <link rel="stylesheet" href="https://unpkg.com/swagger-ui-dist@5/swagger-ui.css" />
  <style>
    body { margin: 0; background: #ffffff; }
  </style>
</head>
<body>
  <div id="swagger-ui"></div>
  <script src="https://unpkg.com/swagger-ui-dist@5/swagger-ui-bundle.js"></script>
  <script>
    window.onload = function() {
      window.ui = SwaggerUIBundle({
        url: '/openapi.yaml',
        dom_id: '#swagger-ui',
        deepLinking: true,
        docExpansion: 'list',
        defaultModelsExpandDepth: -1
      });
    };
  </script>
</body>
</html>
"""


@docs_bp.get("/")
def root_redirect():
    return redirect("/docs", code=302)


@docs_bp.get("/docs")
def swagger_ui():
    return Response(_SWAGGER_HTML, mimetype="text/html; charset=utf-8")


@docs_bp.get("/openapi.yaml")
def openapi_spec():
    spec_path = Path(current_app.config["OPENAPI_SPEC_PATH"])
    if not spec_path.exists():
        raise not_found("Không tìm thấy tệp openapi/openapi.yaml.")
    return Response(spec_path.read_text(encoding="utf-8"), mimetype="text/yaml; charset=utf-8")
