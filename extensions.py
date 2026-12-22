from maltego_trx.decorator_registry import TransformRegistry

registry = TransformRegistry(
    owner="IPWho.org",
    author="IPWho.org",
    host_url="http://127.0.0.1:8080/",
    seed_ids=["ipwho-org-local"],
)
registry.version = "1.0"
