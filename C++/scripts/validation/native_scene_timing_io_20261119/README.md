# Atomic scene timing output

The scene CLI writes its small timing audit to an exclusively created hidden
data file, checks every write, flushes it with `fsync`, and closes it before
publishing the requested final name. On macOS it first uses
`renamex_np(..., RENAME_EXCL)`; the final name is never replaced. Existing
regular files, input files, symbolic links, and dangling links are preserved.

The tested T9 filesystem does not support exclusive rename or hard links.
There the CLI publishes a relative symbolic link atomically after the hidden
data file is complete. The final timing file and its hidden `.data` backing
are both permanent log data. The backing is not a disposable temporary file.
Copy or archive a timing file by dereferencing the final link, or preserve
both the link and its backing in the same directory. The final link remains
usable when the whole directory is moved because its target is a basename.

Only a successfully published final name represents a completed audit.
Failed writes do not create that name, and remove only the unpublished file
owned by the current writer. Cleanup checks the open descriptor before close:
the tested T9 filesystem can change a newly created file's inode when it is
flushed or closed. Existing files occupying the temporary name are never
truncated or removed.

This changes timing-file transport only. It does not change scene scoring,
model comparison, numeric tolerances, or candidate selection. A failed
standard-output write still returns a nonzero exit code, even if a complete
timing audit was already published. The timing schema explicitly excludes
result serialization and output writing.
