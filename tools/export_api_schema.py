"""Extract a service schema to stdout without starting its lifespan."""

import contextlib
import importlib
import json
import os
import sys
from pathlib import Path

service_dir, module_name, attribute = sys.argv[1:]
sys.path.insert(0, str(Path(service_dir).resolve()))


def block_network(event, args):
    if event in {"socket.connect", "socket.bind", "socket.getaddrinfo"}:
        raise RuntimeError("Network access is forbidden during schema extraction")


sys.addaudithook(block_network)

# Isolate contract extraction from developer credentials and telemetry settings.
for key in list(os.environ):
    if key.startswith("ARDP_"):
        del os.environ[key]
os.environ.update(
    {
        "ARDP_PG_DSN": "postgresql://schema:schema@127.0.0.1:1/schema",
        "ARDP_WEB_ORIGIN": "http://schema.invalid",
        "ARDP_PORTAL_PORT": "3000",
        "ARDP_CONNECTOR_URL": "http://schema.invalid",
        "ARDP_CONNECTOR_PREFIX": "/data-connector",
        "ARDP_GOVERNANCE_URL": "http://schema.invalid",
        "ARDP_GOVERNANCE_PREFIX": "/governance",
        "ARDP_PACKAGER_URL": "http://schema.invalid",
        "ARDP_PACKAGER_PREFIX": "/packager",
        "ARDP_EXTRACTOR_URL": "http://schema.invalid",
        "ARDP_EXTRACTOR_PREFIX": "/extractor",
        "ARDP_DOMAIN_CONTEXT_SEMANTIC_URL": "http://schema.invalid",
        "ARDP_DOMAIN_CONTEXT_SEMANTIC_PREFIX": "/domain-context-semantic",
        "ARDP_DOMAIN_CONTEXT_RELATION_URL": "http://schema.invalid",
        "ARDP_DOMAIN_CONTEXT_RELATION_PREFIX": "/domain-context-relation",
        "ARDP_ORCHESTRATOR_CALLBACK_URL": "http://schema.invalid",
        "ARDP_ORCHESTRATOR_PREFIX": "/jobs/definitions",
        "ARDP_CALLBACK_SECRET": "schema-extraction-only",
        "ARDP_OUTSOURCED_TIMEOUT_S": "1",
        "ARDP_OTEL_EXPORTER": "off",
        "ARDP_OTEL_ENDPOINT": "http://schema.invalid",
    }
)

with contextlib.redirect_stdout(sys.stderr):
    target = getattr(importlib.import_module(module_name), attribute)
    app = target() if attribute == "create_app" else target
    schema = app.openapi()

sys.stdout.reconfigure(encoding="utf-8")
json.dump(schema, sys.stdout, ensure_ascii=False, sort_keys=True)
