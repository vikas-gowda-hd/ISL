#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export PYTHONUTF8=1
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
if [ ! -x .venv/bin/python ]; then
    if command -v python3.12 >/dev/null; then
        python3.12 -m venv .venv
    elif command -v uv >/dev/null; then
        uv venv --python 3.12 --seed .venv
    else
        printf 'Python 3.12 with venv or uv is needed. See README.md.\n'
        exit 1
    fi
fi
if ! .venv/bin/python scripts/ready.py; then
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python scripts/ready.py
fi

MODE="app"
PORT="8501"
EXTRA_ARGS=()
while [ "$#" -gt 0 ]; do
    case "$1" in
        --offline)
            export ORBIT_OFFLINE=1
            shift
            ;;
        --test)
            MODE="test"
            shift
            ;;
        --benchmark)
            MODE="benchmark"
            shift
            ;;
        --server.port)
            if [ "$#" -lt 2 ]; then
                printf 'Missing value for --server.port\n' >&2
                exit 2
            fi
            PORT="$2"
            EXTRA_ARGS+=("$1" "$2")
            shift 2
            ;;
        --server.port=*)
            PORT="${1#--server.port=}"
            EXTRA_ARGS+=("$1")
            shift
            ;;
        *)
            EXTRA_ARGS+=("$1")
            shift
            ;;
    esac
done

case "$MODE" in
    test)
        exec .venv/bin/python -m pytest -q "${EXTRA_ARGS[@]}"
        ;;
    benchmark)
        exec .venv/bin/python benchmark.py "${EXTRA_ARGS[@]}"
        ;;
    app)
        printf 'Orbit Witness is starting at http://127.0.0.1:%s\n' "$PORT"
        exec .venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.headless false "${EXTRA_ARGS[@]}"
        ;;
esac
