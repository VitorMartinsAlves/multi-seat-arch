#!/usr/bin/env python3
"""Fix owner-only revocation in the pinned AGL DRM lease manager."""
from pathlib import Path
import sys

MARKER = "MULTI_SEAT_ARCH_LEASE_OWNER"


def replace(path: Path, old: str, new: str):
    text = path.read_text()
    if new in text:
        return
    if text.count(old) != 1:
        raise RuntimeError(f"DLM upstream anchor changed: {path}")
    path.write_text(text.replace(old, new, 1))


def patch_tree(root: Path):
    main = root / "drm-lease-manager/main.c"
    replace(main, """		case LS_REQ_RELEASE_LEASE:
		case LS_REQ_CLIENT_DISCONNECT:
			ls_disconnect_client(ls, req.client);
			req.lease_handle->user_data = NULL;""",
            """		case LS_REQ_RELEASE_LEASE:
		case LS_REQ_CLIENT_DISCONNECT:
			/* MULTI_SEAT_ARCH_LEASE_OWNER: a contender disconnecting
			 * must not revoke the currently running compositor. */
			if (req.lease_handle->user_data != req.client) {
				ls_disconnect_client(ls, req.client);
				break;
			}
			ls_disconnect_client(ls, req.client);
			req.lease_handle->user_data = NULL;""")
    replace(main, """				ls_disconnect_client(ls, req.client);
				lm_lease_revoke(lm, req.lease_handle);
			}""",
            """				ls_disconnect_client(ls, req.client);
				req.lease_handle->user_data = NULL;
				lm_lease_revoke(lm, req.lease_handle);
				lm_lease_close(req.lease_handle);
			}""")
    # For MSA an explicit configuration is a contract, not a suggestion.
    # Do not silently run with a default set of connectors on parse failure.
    replace(main, """	int num_configs = parse_config(config_file, &lease_configs);""",
            """	int num_configs = parse_config(config_file, &lease_configs);
	if (num_configs <= 0) {
		ERROR_LOG("MSA: no valid configured leases\\n");
		return EXIT_FAILURE;
	}""")
    replace(main, """	assert(count_ids > 0);""",
            """	if (count_ids != num_configs) {
		ERROR_LOG("MSA: not all configured displays could be leased\\n");
		lm_destroy(lm);
		release_config(num_configs, lease_configs);
		return EXIT_FAILURE;
	}""")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch-dlm-ownership.py SOURCE")
    patch_tree(Path(sys.argv[1]))
