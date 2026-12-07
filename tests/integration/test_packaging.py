import re
import tomllib
from pathlib import Path


def test_dockerfile_installs_bridge_package_in_builder():
    """Post-uv migration: the bridge package ships via the builder's
    `uv pip install --prefix=/install /build`, then arrives in the
    runtime stage through `COPY --from=builder /install /usr/local`.

    Runtime stage no longer has pip and no longer needs `COPY src/`.
    """
    dockerfile = (Path(__file__).resolve().parents[2] / "Dockerfile").read_text()

    # Builder stage installs the package from /build/ via uv.
    assert "COPY src/ /build/src/" in dockerfile
    assert "COPY pyproject.toml VERSION /build/" in dockerfile
    assert "uv pip install --system --no-cache --no-deps --prefix=/install /build" in dockerfile

    # Runtime stage picks up the installed package via the existing /install copy.
    assert "COPY --from=builder /install /usr/local" in dockerfile

    # Runtime stage must NOT try to install pip-style — pip has been
    # stripped from the runtime image.
    assert "pip install --no-deps --no-cache-dir -e /app" not in dockerfile
    assert "COPY src/ /app/src/" not in dockerfile


def test_dockerfile_installs_gstreamer_runtime_libraries():
    dockerfile = (Path(__file__).resolve().parents[2] / "Dockerfile").read_text()

    for package in (
        "gstreamer1.0-plugins-base",
        "gstreamer1.0-pulseaudio",
        "gir1.2-gstreamer-1.0",
        "libcairo2",
        "libgirepository-2.0-0",
    ):
        assert package in dockerfile


def test_entrypoint_sets_ha_config_dir_before_config_diagnostics():
    entrypoint = (Path(__file__).resolve().parents[2] / "entrypoint.sh").read_text()

    assert entrypoint.index("export CONFIG_DIR=/data") < entrypoint.rindex("_refresh_config_diagnostics")


def test_entrypoint_reports_audio_uid_mismatch_diagnostics():
    entrypoint = (Path(__file__).resolve().parents[2] / "entrypoint.sh").read_text()

    assert "RUNTIME_UID=$(id -u" in entrypoint
    assert 'APP_RUNTIME_SPEC="${APP_RUNTIME_UID}:${APP_RUNTIME_GID}"' in entrypoint
    assert "gosu" in entrypoint
    assert "AUDIO_PROBE_STATUS" in entrypoint
    assert "User-scoped audio socket targets UID" in entrypoint
    assert "App UID:" in entrypoint


def test_entrypoint_waits_for_cold_boot_dependencies_before_launch():
    entrypoint = (Path(__file__).resolve().parents[2] / "entrypoint.sh").read_text()

    assert "STARTUP_DEPENDENCY_WAIT_ATTEMPTS" in entrypoint
    assert "STARTUP_DEPENDENCY_WAIT_DELAY_SECONDS" in entrypoint
    assert "Waiting for startup dependencies before launching bridge" in entrypoint
    assert "Startup Wait:" in entrypoint
    assert "_configured_devices_present" in entrypoint


def test_entrypoint_reports_component_versions_in_diagnostics_banner():
    entrypoint = (Path(__file__).resolve().parents[2] / "entrypoint.sh").read_text()

    # Component versions must be captured.
    assert "bluetoothctl --version" in entrypoint
    assert "uname -r" in entrypoint
    assert "python3 --version" in entrypoint
    assert "Server Name:" in entrypoint
    assert "Server Version:" in entrypoint

    # And rendered in the diagnostics banner.
    for label in ("Kernel:", "Python:", "BlueZ:", "Audio Srv:"):
        assert label in entrypoint, f"missing {label!r} in diagnostics banner"


def test_dockerfile_installs_gosu_for_runtime_uid_switch():
    dockerfile = (Path(__file__).resolve().parents[2] / "Dockerfile").read_text()

    assert "gosu" in dockerfile


def test_docker_compose_passes_audio_uid_to_container():
    compose = (Path(__file__).resolve().parents[2] / "docker-compose.yml").read_text()

    assert "- AUDIO_UID=${AUDIO_UID:-1000}" in compose
    assert "- AUDIO_GID=${AUDIO_GID:-1000}" in compose


def test_rpi_check_mentions_container_uid_audio_troubleshooting():
    script = (Path(__file__).resolve().parents[2] / "deployment" / "raspberry-pi" / "check.sh").read_text()

    assert "auto-run the bridge process as AUDIO_UID" in script
    assert "docker exec sendspin-client ps -o user:20,pid,command -C python3" in script
    assert "docker logs --tail 80 sendspin-client" in script


def test_armv7_publish_workflow_builds_pinned_aiosendspin_and_smoke_tests_import():
    workflow = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml").read_text()

    assert "scripts/check_sendspin_compat.py" in workflow
    assert "aiosendspin_version" in workflow
    assert workflow.count('--expect-aiosendspin "${{ needs.prepare.outputs.aiosendspin_version }}"') == 2
    assert "linux/arm/v7" in workflow


def test_requirements_pin_aiosendspin_for_all_architectures():
    requirements = (Path(__file__).resolve().parents[2] / "requirements.txt").read_text()

    assert re.search(r"aiosendspin(\[server\])?==\d+\.\d+\.\d+", requirements), (
        "aiosendspin must be pinned in requirements.txt"
    )


def test_dockerfile_installs_requirements_without_sendspin_package():
    dockerfile = (Path(__file__).resolve().parents[2] / "Dockerfile").read_text()

    assert '"aiosendspin~=4.3"' not in dockerfile
    assert "gstreamer1.0-pulseaudio" in dockerfile
    assert "sendspin==" not in dockerfile
    assert "SENDSPIN_VERSION" not in dockerfile


def test_render_demo_pins_aiosendspin_without_sendspin():
    root = Path(__file__).resolve().parents[2]
    pyproject = tomllib.loads((root / "pyproject.toml").read_text())
    runtime = pyproject["project"]["dependencies"]
    aiosendspin = next(requirement for requirement in runtime if requirement.startswith("aiosendspin=="))
    demo = (root / "requirements-demo.txt").read_text()
    render = (root / "render.yaml").read_text()

    assert not re.search(r"^sendspin(?:\[.*\])?[=<>~]", demo, re.MULTILINE)
    assert aiosendspin in demo
    assert "pip install --no-deps sendspin" not in render


def test_ci_verifies_locked_dev_tool_versions():
    root = Path(__file__).resolve().parents[2]
    lint = (root / ".github" / "workflows" / "_lint.yml").read_text()
    test = (root / ".github" / "workflows" / "_test.yml").read_text()

    for workflow in (lint, test):
        assert "uv sync --locked --extra dev" in workflow
        assert "scripts/check_locked_dev_tools.py" in workflow
        assert "uv sync --frozen --extra dev" not in workflow


def test_lint_ci_installs_native_pygobject_build_dependencies():
    lint = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "_lint.yml").read_text()

    assert lint.index("Install system dependencies") < lint.index("uv sync --locked --extra dev")
    for package in ("libcairo2-dev", "libgirepository-2.0-dev", "pkg-config"):
        assert package in lint


def test_dependency_prs_build_and_smoke_test_the_docker_image():
    workflow = (Path(__file__).resolve().parents[2] / ".github" / "workflows" / "docker-smoke.yml").read_text()

    assert "docker build" in workflow
    assert "scripts/check_sendspin_compat.py" in workflow
    assert '--expect-aiosendspin "${{ steps.versions.outputs.aiosendspin }}"' in workflow
    assert "scripts/check_container_runtime.py" in workflow


def test_wheel_ships_the_sync_core():
    pyproject = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text())
    assert pyproject["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == [
        "src/sendspin_bridge",
        "src/sendspin_sync",
    ]


def test_entrypoint_degrades_gracefully_without_optional_capabilities(tmp_path):
    """Least-privilege containers without CAP_NET_ADMIN/CAP_NET_RAW must still start (#607)."""
    import os
    import re
    import subprocess

    entrypoint = (Path(__file__).resolve().parents[2] / "entrypoint.sh").read_text()
    fn_match = re.search(
        r"(_available_ambient_caps\(\)\s*\{.*?\n\}\n\n_exec_sendspin_client\(\)\s*\{.*?\n\})",
        entrypoint,
        re.DOTALL,
    )
    assert fn_match is not None

    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    log_file = tmp_path / "setpriv.log"
    fake_setpriv = fake_bin / "setpriv"
    fake_setpriv.write_text(
        "#!/bin/bash\n"
        "caps=''\n"
        'for arg in "$@"; do\n'
        '  case "$arg" in\n'
        '    --ambient-caps=*) caps="${arg#--ambient-caps=}" ;;\n'
        "  esac\n"
        "done\n"
        'if [ -n "$caps" ]; then\n'
        '  IFS="," read -ra req <<< "$caps"\n'
        '  for c in "${req[@]}"; do\n'
        '    case ",${ALLOWED_CAPS:-}," in\n'
        '      *",$c,"*) ;;\n'
        "      *) exit 1 ;;\n"
        "    esac\n"
        "  done\n"
        "fi\n"
        'if [ "${@: -1}" = "true" ]; then\n'
        "  exit 0\n"
        "fi\n"
        f'printf "%s\\n" "$*" > "{log_file}"\n'
        "exit 0\n"
    )
    fake_setpriv.chmod(0o755)

    harness = tmp_path / "harness.sh"
    harness.write_text(
        "#!/bin/bash\nset -e\n"
        + fn_match.group(1)
        + "\nAPP_RUNTIME_SPEC=1000:1000\nAPP_RUNTIME_UID=1000\nAPP_RUNTIME_GID=1000\nAPP_RUNTIME_USER=sendspin\n"
        + "_exec_sendspin_client\n"
    )
    harness.chmod(0o755)

    for allowed, expected_caps in (
        ("", None),
        ("+net_admin", "+net_admin"),
        ("+net_admin,+net_raw", "+net_admin,+net_raw"),
    ):
        log_file.unlink(missing_ok=True)
        env = {
            **os.environ,
            "PATH": f"{fake_bin}:{os.environ.get('PATH', '')}",
            "ALLOWED_CAPS": allowed,
        }
        proc = subprocess.run(["/bin/bash", str(harness)], env=env, capture_output=True, text=True, check=False)
        assert proc.returncode == 0, proc.stdout + proc.stderr
        recorded = log_file.read_text()
        if expected_caps is None:
            assert "--inh-caps" not in recorded
            assert "--ambient-caps" not in recorded
        else:
            assert f"--inh-caps={expected_caps}" in recorded
            assert f"--ambient-caps={expected_caps}" in recorded


def test_docker_and_release_workflow_never_embed_github_app_private_key():
    root = Path(__file__).resolve().parents[2]
    dockerfile = (root / "Dockerfile").read_text()
    release_yml = (root / ".github" / "workflows" / "release.yml").read_text()

    for secret_name in ("BUGREPORTER_PRIVATE_KEY", "GITHUB_APP_PRIVATE_KEY"):
        assert secret_name not in dockerfile
        assert secret_name not in release_yml
