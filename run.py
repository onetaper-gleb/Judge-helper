"""Run locally: python run.py. Production: waitress-serve --call judge_helper:create_app."""

from judge_helper import create_app

app = create_app()

if __name__ == "__main__":
    from waitress import serve
    serve(app, host="127.0.0.1", port=5000)
