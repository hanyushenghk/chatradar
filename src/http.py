"""Local JSON endpoints. The gateway owns transport, origin and body limits."""
import recognition

from .contracts import Invalid, require
from .imports import preview


def _state(store, query):
    return store.state(query.get("space", ["demo"])[0], query.get("date", [None])[0])


def _model_status(store, query):
    import digest
    return digest.status()


def _digest(store, body):
    import digest
    require(isinstance(body.get("date"), str), "请选择简报日期")
    state = store.state(body.get("space"), body["date"])
    try:
        return digest.generate(state)
    except ValueError as exc:
        raise Invalid(str(exc)) from None


# No fallback endpoint. Unknown paths and wrong verbs are rejected at the gateway.
ROUTES = {
    "GET": {
        "/api/recognizers": lambda store, query: recognition.status(),
        "/api/model-status": _model_status,
        "/api/state": _state,
    },
    "POST": {
        "/api/preview": lambda store, body: preview(body.get("space"), body.get("files")),
        "/api/import": lambda store, body: store.add(body.get("space"), body.get("files")),
        "/api/prefs": lambda store, body: store.preferences(body.get("space"), body.get("patch")),
        "/api/clear": lambda store, body: store.clear(body.get("space"), body.get("confirm")),
        "/api/ai": lambda store, body: store.summarize(body.get("space"), body.get("ids")),
        "/api/demo-event": lambda store, body: store.demo_event(body.get("space"), body.get("action")),
        "/api/digest": _digest,
    },
}
