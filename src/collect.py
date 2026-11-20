"""Download every raw source used by the pipeline.

Each layer module owns its own ``download()``; this module only calls them, so
four people never edit the same file. Idempotent: a source already present in
``data/raw/`` is skipped by the layer's own function.
"""
import importlib

LAYERS = ("referential", "census", "connectivity", "accessibility", "population")

# population owns three sources with their own entry points
EXTRA_DOWNLOADS = (
    ("population", "download_dem"),
    ("population", "download_smod"),
)


def main():
    for name in LAYERS:
        module = importlib.import_module(f"src.{name}")
        download = getattr(module, "download", None)
        if download is None:
            print(f"{name}: no download() function yet - skipped")
            continue
        print(f"--- {name}")
        download()

    for name, attribute in EXTRA_DOWNLOADS:
        module = importlib.import_module(f"src.{name}")
        function = getattr(module, attribute, None)
        if function is None:
            print(f"{name}.{attribute}: not implemented yet - skipped")
            continue
        print(f"--- {name}.{attribute}")
        function()


if __name__ == "__main__":
    main()
