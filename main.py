from flask import (
    Flask,
    render_template,
    request,
    abort
)

from content_generator import autocomplete


app = Flask(__name__)

VALID_TYPES = {"date_profile", "love_letter"}


@app.route("/")
def index():
    return render_template("index.html")

@app.route("/_generate")
def generate_game_description():
    # Only respond, if a custom header was set
    if "X-Button-Callback" not in request.headers:
        abort(403)

    type_ = request.args.get("type")
    if type_ not in VALID_TYPES:
        abort(400, description=f"Invalid type {type_!r}; expected one of {sorted(VALID_TYPES)}.")

    data = autocomplete.generate_letter(type_)
    return data, 200

@app.route("/_refresh")
def refresh_suggestion_cache():
    # Only respond to cron request from App Engine
    # (The X- headers are stripped by App Engine when they originate from external sources)
    # https://cloud.google.com/appengine/docs/flexible/nodejs/scheduling-jobs-with-cron-yaml
    if "X-Appengine-Cron" not in request.headers:
        abort(403)

    autocomplete.refresh_and_upload_cache()
    return "OK", 200
