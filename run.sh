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
WEB_PORT="8000"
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
        --web)
            MODE="web"
            shift
            ;;
        --web-dev)
            MODE="web-dev"
            shift
            ;;
        --port)
            if [ "$#" -lt 2 ]; then
                printf 'Missing value for --port\n' >&2
                exit 2
            fi
            WEB_PORT="$2"
            shift 2
            ;;
        --port=*)
            WEB_PORT="${1#--port=}"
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

ensure_api_deps() {
    if ! .venv/bin/python -c "import fastapi, uvicorn, websockets" >/dev/null 2>&1; then
        .venv/bin/python -m pip install -r requirements-api.txt
    fi
}

ensure_web_dist() {
    if [ ! -d web/node_modules ]; then
        npm --prefix web install
    fi
    if [ ! -f web/dist/index.html ]; then
        npm --prefix web run build
    fi
}

case "$MODE" in
    test)
        exec .venv/bin/python -m pytest -q "${EXTRA_ARGS[@]}"
        ;;
    benchmark)
        exec .venv/bin/python benchmark.py "${EXTRA_ARGS[@]}"
        ;;
    web)
        ensure_api_deps
        ensure_web_dist
        printf 'Orbit Witness 3D Web App is starting at http://127.0.0.1:%s\n' "$WEB_PORT"
        exec .venv/bin/python -m uvicorn api.server:app --host 127.0.0.1 --port "$WEB_PORT" "${EXTRA_ARGS[@]}"
        ;;
    web-dev)
        ensure_api_deps
        if [ ! -d web/node_modules ]; then
            npm --prefix web install
        fi
        printf 'Starting FastAPI (http://127.0.0.1:%s) and Vite dev server (http://127.0.0.1:5173)\n' "$WEB_PORT"
        .venv/bin/python -m uvicorn api.server:app --host 127.0.0.1 --port "$WEB_PORT" "${EXTRA_ARGS[@]}" &
        API_PID=$!
        trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM
        npm --prefix web run dev
        ;;
    app)
        printf 'Orbit Witness is starting at http://127.0.0.1:%s\n' "$PORT"
        exec .venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.headless false "${EXTRA_ARGS[@]}"
        ;;
esac
