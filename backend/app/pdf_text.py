"""Bounded subprocess for untrusted PDF text extraction, invoked by intelligence.py.

No network or application database access. On Linux the child is limited to
512 MiB virtual memory and six CPU seconds; parent also enforces a wall timeout.
"""

import sys
from pathlib import Path


def main():
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
        resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
        resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
    except ImportError:
        pass  # The parent timeout still applies on non-POSIX development machines.
    from pypdf import PdfReader

    path = Path(sys.argv[1])
    reader = PdfReader(path)
    if reader.is_encrypted:
        raise ValueError("Encrypted PDF")
    remaining = 45000
    for page in reader.pages[:30]:
        content = (page.extract_text() or "")[: min(8000, remaining)]
        sys.stdout.write(content + "\n")
        remaining -= len(content) + 1
        if remaining <= 0:
            break


if __name__ == "__main__":
    main()
