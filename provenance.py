"""Fingerprint tracked and untracked RTL generator sources, including vendored dependencies."""
import hashlib
import os
import subprocess


def git_revision(path):
    subprocess.check_call(["git", "-C", str(path), "rev-parse", "--is-inside-work-tree"],
                          stdout=subprocess.DEVNULL)
    result = subprocess.run(["git", "-C", str(path), "rev-parse", "--verify", "--quiet", "HEAD"],
                            capture_output=True, text=True)
    return result.stdout.strip() if result.returncode == 0 else "uncommitted"


def git_state(path):
    names = subprocess.check_output(["git", "-C", str(path), "ls-files", "-z",
                                     "--cached", "--others", "--exclude-standard", "--", "."])
    tree = hashlib.sha256()
    # Vendored dependencies share the parent Git repository; hash their actual source files.
    for name in sorted(set(names.split(b"\0")) - {b""}):
        file = path / os.fsdecode(name)
        tree.update(name + b"\0")
        if file.is_symlink():
            tree.update(b"link\0" + os.fsencode(os.readlink(file)))
        elif file.exists():
            tree.update(b"file\0" + hashlib.sha256(file.read_bytes()).digest())
        else:
            tree.update(b"deleted\0")
    return {"revision": git_revision(path), "tree_sha256": tree.hexdigest()}
