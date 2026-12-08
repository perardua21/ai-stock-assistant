"""macOS CPU optimized daily pipeline."""

import os

os.environ.setdefault("CHRONOS_DEVICE", "cpu")
os.environ.setdefault("CHRONOS_BATCH_SIZE", "8")
os.environ.setdefault("CHRONOS_CODES_PER_BATCH", "5")

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("VECLIB_MAXIMUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")


def main():
    import torch

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)

    print("=== macOS Chronos 설정 ===")
    print("Device:", os.environ["CHRONOS_DEVICE"])
    print("Batch:", os.environ["CHRONOS_BATCH_SIZE"])
    print("Codes per batch:", os.environ["CHRONOS_CODES_PER_BATCH"])
    print("CPU threads:", torch.get_num_threads())
    print("Interop threads:", torch.get_num_interop_threads())

    from ai.pipeline.run_daily import main as run_daily

    run_daily()


if __name__ == "__main__":
    main()
