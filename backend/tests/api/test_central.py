"""What goes to TALA Central, and when. A small server plays its part; the real one is in ../../../central."""
import base64
import json
import threading
from datetime import date, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client

from tala.accounts import service as accounts
from tala.accounts.models import Role, Session
from tala.api import container
from tala.api.container import UseCases
from tala.breast.application.analyze import AnalyzeMammograms, RunDemoCase
from tala.central import client as calls
from tala.central import service
from tala.central.models import HelpRequest, Link, Outgoing
from tala.hospital_link import connection
from tala.hospital_link import service as hospital_link
from tests.fakes import FakeCatalog, FakeDecoder, FakeDetector, policy

KEY = Ed25519PrivateKey.generate()
PUBLIC_KEY = base64.b64encode(KEY.public_key().public_bytes_raw()).decode()


def licence(days=365, key=KEY):
    content = {"hospital": "HGR Goma", "plan": "Standard", "expires": (date.today() + timedelta(days)).isoformat()}
    signed = "TALA1." + base64.urlsafe_b64encode(json.dumps(content).encode()).decode().rstrip("=")
    return f"{signed}.{base64.urlsafe_b64encode(key.sign(signed.encode())).decode().rstrip('=')}"


class Central:
    def __init__(self):
        self.state = {"hospital": "HGR Goma", "licence": licence(), "images_allowed": True, "release": None}
        self.syncs, self.images, self.status = [], {}, 200
        central = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self, status, body):
                content = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def _body(self):
                return self.rfile.read(int(self.headers["Content-Length"]))

            def do_POST(self):
                body = json.loads(self._body())
                if self.path == "/api/v1/enroll":
                    if body["code"] != "BON":
                        return self._answer(403, {"message": "Ce code est incorrect."})
                    return self._answer(200, {"key": "cle", "licence_public_key": PUBLIC_KEY, **central.state})
                assert self.headers["Authorization"] == "Bearer cle"
                if central.status != 200:
                    return self._answer(central.status, {"message": "Plus connectée."})
                central.syncs.append(body)
                self._answer(200, {"refused": 0, **central.state})

            def do_PUT(self):
                central.images[self.path] = self._body()
                self._answer(200, {"status": "ok"})

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.address = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def items(self):
        return [item for sync in self.syncs for item in sync["items"]]


@pytest.fixture
def central():
    central = Central()
    yield central
    central.server.shutdown()
    central.server.server_close()


def signed_in(name, role):
    token = Session.open(accounts.create(name, "4826", role, by="test"))
    return Client(headers={"host": "127.0.0.1", "authorization": f"Bearer {token}"})


@pytest.fixture
def chef(db, monkeypatch):
    cache.clear()
    detector = FakeDetector()
    detector.scores = {"L1.dcm": 0.9, "L2.dcm": 0.7}
    analyze = AnalyzeMammograms(FakeDecoder(), detector, policy(0.5))
    use_cases = UseCases(analyze, RunDemoCase(FakeCatalog(), analyze))
    monkeypatch.setattr(container, "use_cases", lambda: use_cases)
    monkeypatch.setattr(container, "prepare_images", lambda uploads, labels: [
        {"side": "L", "view": "CC", "png": base64.b64encode(b"anonyme").decode()}])
    return signed_in("Chef", Role.ADMINISTRATOR)


def connect(client, central, code="BON"):
    return client.post("/api/central", {"address": central.address, "code": code}, "application/json")


def files():
    return [SimpleUploadedFile("L1.dcm", b"Marie"), SimpleUploadedFile("L2.dcm", b"Marie2")]


def analyse(client):
    return client.post("/api/breast/analyses", {"files": files()}).json()["exam"]


def give_opinion(client, exam, share=False, **changes):
    opinion = {"agrees": False, "conclusion": "cancer", "basis": "biopsy", **changes}
    return client.post("/api/breast/feedback", {"exam": exam, "opinions": json.dumps({"L": opinion}),
                                                **({"files": files()} if share else {})})


def test_without_a_connection_nothing_is_kept(chef):
    exam = analyse(chef)
    assert len(exam) == 32
    assert Outgoing.objects.count() == 0
    assert chef.get("/api/central").json()["connected"] is False
    assert give_opinion(chef, exam).status_code == 400
    service.send_all({})  # does nothing


def test_the_figures_of_an_exam_are_sent_without_anything_about_the_patient(chef, central):
    assert connect(chef, central).json()["licence"]["state"] == "valid"
    exam = analyse(chef)
    assert give_opinion(chef, exam).json() == {"images": 0}
    assert give_opinion(chef, exam, agrees=True).status_code == 200  # changed their mind: only this one is sent
    service.send_all({"accounts": 3})
    sent, opinion = central.items
    assert set(sent) == {"kind", "exam", "day", "model", "threshold", "version", "seconds", "images", "breasts"}
    assert sent["breasts"] == [{"side": "L", "views": 2, "score": pytest.approx(0.8), "flagged": True,
                                "outcome": "suspicious"}]
    assert opinion == {"kind": "feedback", "exam": exam, "side": "L", "agrees": True, "conclusion": "cancer",
                       "basis": "biopsy"}
    assert central.syncs[0]["status"]["accounts"] == 3
    assert "L1.dcm" not in json.dumps(central.syncs)
    state = chef.get("/api/central").json()
    assert (state["waiting"], state["problem"]) == (0, "")


def test_everything_waits_while_there_is_no_internet(chef, central):
    connect(chef, central)
    analyse(chef)
    address = central.address
    Link.objects.update(address="http://127.0.0.1:1")
    service.send_all({})
    state = chef.get("/api/central").json()
    assert state["waiting"] == 1 and "ne répond pas" in state["problem"]
    Link.objects.update(address=address)
    service.send_all({})
    assert len(central.items) == 1
    central.status = 401
    analyse(chef)
    service.send_all({})
    assert chef.get("/api/central").json()["problem"] == "Plus connectée."
    assert Outgoing.objects.count() == 1


def test_images_need_both_agreements_and_the_doctors_choice(chef, central):
    connect(chef, central)
    exam = analyse(chef)
    assert give_opinion(chef, exam, share=True).status_code == 400  # the administrator has not accepted
    assert Outgoing.objects.filter(kind="feedback").count() == 0

    accept = {"images_accepted": True}
    assert chef.patch("/api/central", accept, "application/json").json()["images_accepted"] is True
    give_opinion(chef, exam)
    assert Outgoing.objects.filter(kind="image").count() == 0  # the doctor did not share them
    assert give_opinion(chef, exam, share=True).json() == {"images": 1}
    give_opinion(chef, exam, share=True)
    service.send_all({})
    [(path, content)] = central.images.items()
    assert content == b"anonyme" and f"exam={exam}&side=L&view=CC" in path

    give_opinion(chef, exam, share=True)
    central.state["images_allowed"] = False  # TALA Central withdraws it: what waits is deleted
    service.send_all({})
    assert len(central.images) == 1 and Outgoing.objects.count() == 0
    assert chef.patch("/api/central", {"images_accepted": False}, "application/json").status_code == 200
    assert chef.patch("/api/central", accept, "application/json").status_code == 400


def test_only_an_administrator_changes_the_connection(chef, central):
    doctor = signed_in("Dr Mbuyi", Role.DOCTOR)
    assert connect(doctor, central).status_code == 403
    assert doctor.delete("/api/central").status_code == 403
    assert connect(chef, central, code="FAUX").json()["detail"]["message"] == "Ce code est incorrect."
    connect(chef, central)
    assert doctor.get("/api/central").json()["hospital"] == "HGR Goma"
    assert "cle" not in doctor.get("/api/central").content.decode()
    analyse(chef)
    assert chef.delete("/api/central").json()["connected"] is False
    assert Outgoing.objects.count() == 0


def test_addresses_need_https():
    assert calls.normalise(" central.tala.cd/ ") == "https://central.tala.cd"
    assert calls.normalise("http://127.0.0.1:3000") == "http://127.0.0.1:3000"
    for wrong in ("http://central.tala.cd", "", "https://a/b", "ftp://a", "https://u:p@a"):
        with pytest.raises(ValueError):
            calls.normalise(wrong)


def test_an_expired_licence_never_stops_an_analysis(chef, central):
    central.state["licence"] = licence(days=-1)
    assert connect(chef, central).json()["licence"]["state"] == "expired"
    assert len(analyse(chef)) == 32
    central.state["licence"] = licence(days=10)
    service.send_all({})
    assert chef.get("/api/central").json()["licence"]["state"] == "ending"


def test_a_licence_file_is_checked(chef, settings_override):
    def load(text):
        return chef.patch("/api/central", {"licence": text}, "application/json")

    assert load(licence()).status_code == 400  # no key to check it with
    settings_override(LICENCE_PUBLIC_KEY=PUBLIC_KEY)
    for wrong in (licence(key=Ed25519PrivateKey.generate()), "TALA1.x.y", "x", licence()[:-4] + "AAAA"):
        assert load(wrong).status_code == 400
    state = load(licence() + "\n").json()
    assert (state["connected"], state["hospital"], state["licence"]["plan"]) == (False, "HGR Goma", "Standard")


def test_only_a_newer_version_is_announced(chef, central):
    central.state["release"] = {"version": "1.10.0", "notes": "Mieux"}
    assert connect(chef, central).json()["release"] == {"version": "1.10.0", "notes": "Mieux"}
    central.state["release"] = {"version": "0.0.0", "notes": ""}
    service.send_all({})
    assert chef.get("/api/central").json()["release"] is None


def test_a_computer_passes_everything_to_its_hospital_server(chef, central, settings_override, monkeypatch):
    """Both sides share this test's database: what is received replaces what was sent."""
    connect(chef, central)
    service.accept_images(True)
    exam = service.add_exam({"model": "m", "evaluation": {"threshold": 0.5}, "breasts": []}, 4, 9.04)
    service.add_images(exam, [{"side": "L", "view": "CC", "png": base64.b64encode(b"anonyme").decode()}])
    given, sizes = [], []
    service.add_images(exam, [{"side": "R", "view": "CC", "png": base64.b64encode(b"autre").decode()}])
    service.relay_all(lambda items: given.extend(items) or sizes.append(len(items)) or True)
    assert sizes == [1, 1, 1]  # images one by one
    assert Outgoing.objects.count() == 0

    assert chef.post("/api/central/items", given, "application/json").status_code == 404  # only on that server
    settings_override(ROOT_URLCONF="tala.api.hospital_server_urls", IS_HOSPITAL_SERVER=True)
    doctor = signed_in("Dr Mbuyi", Role.DOCTOR)
    assert doctor.post("/api/central/items", json.loads(json.dumps(given)), "application/json").status_code == 204
    service.send_all({})
    assert [i["exam"] for i in central.items] == [exam]
    assert list(central.images.values()) == [b"anonyme", b"autre"]

    service.accept_images(False)
    doctor.post("/api/central/items", given, "application/json")
    assert not Outgoing.objects.filter(kind="image").exists()


def test_each_computer_is_described_without_naming_anyone(chef, central, settings_override, tmp_path):
    settings_override(DATA_DIR=tmp_path)
    for seconds in (30, 10, 20):
        service.add_exam({"model": "m", "evaluation": {"threshold": 0.5}, "breasts": []}, 4, seconds)
    facts = service.this_computer()
    assert (facts["seconds"], facts["computer"]) == (20, (tmp_path / "computer.id").read_text())
    assert facts["memory_gb"] > 0 and facts["version"] == "0.0.0"
    assert service.this_computer()["computer"] == facts["computer"]  # the same each time

    # Connected to a hospital server: it waits with the rest, and is passed on.
    service.describe_this_computer()
    service.describe_this_computer()  # replaced, not added
    given = []
    service.relay_all(lambda items: given.extend(items) or True)
    assert [(i["kind"], i["data"]["computer"]) for i in given] == [("computer", facts["computer"])]

    # Used alone: in its own sync.
    connect(chef, central)
    service.send_all({"accounts": 1, **service.this_computer()})
    assert central.syncs[-1]["status"]["computer"] == facts["computer"]


def test_a_computer_keeps_what_its_hospital_server_cannot_take(chef, settings_override, monkeypatch):
    settings_override(HOSPITAL_SERVER="127.0.0.1:1")
    analyse(chef)
    monkeypatch.setattr(hospital_link, "logins", hospital_link.Logins())
    service.relay_all(hospital_link.relay)  # nobody is signed in there
    hospital_link.logins.keep(1, "jeton")
    service.relay_all(hospital_link.relay)  # unreachable
    assert Outgoing.objects.count() == 1
    for status, waiting in ((500, 1), (204, 0)):
        monkeypatch.setattr(connection, "ask", lambda *args, status=status: (status, None))
        service.relay_all(hospital_link.relay)
        assert Outgoing.objects.count() == waiting
    analyse(chef)
    monkeypatch.setattr(connection, "ask", lambda *args: (400, None))
    service.relay_all(hospital_link.relay)  # refused for good: must not block what comes next
    assert Outgoing.objects.count() == 0


# --- Requests for help (#39)

def ask(client, message="Le serveur ne démarre plus.", **more):
    return client.post("/api/help", {"message": message, **more}, "application/json")


def test_a_request_for_help_needs_a_connection_and_an_administrator(chef, central):
    res = ask(chef)
    assert res.status_code == 400 and "pas connecté à TALA Central" in res.json()["detail"]["message"]
    connect(chef, central)
    assert ask(signed_in("Dr Mbuyi", Role.DOCTOR)).status_code == 403
    assert "Écrivez votre message" in ask(chef, "  ").json()["detail"]["message"]
    assert "dépasse 4000" in ask(chef, "x" * 4001).json()["detail"]["message"]
    assert HelpRequest.objects.count() == 0


def test_a_request_for_help_waits_for_internet_with_the_log_and_gets_its_answer(chef, central, settings_override,
                                                                                tmp_path):
    connect(chef, central)
    log = tmp_path / "server.log"
    log.write_text("".join(f"ligne {i}\n" for i in range(20_000)), encoding="utf-8")
    settings_override(LOG_FILE=log)
    address = central.address
    Link.objects.update(address="http://127.0.0.1:1")  # no internet
    res = ask(chef, include_logs=True)
    assert res.status_code == 201
    made = res.json()
    assert (made["author"], made["logs"], made["sent"], made["answer"]) == ("Chef", True, False, "")
    service.send_all({})
    assert chef.get("/api/help").json()[0]["sent"] is False

    Link.objects.update(address=address)
    service.send_all({})
    [sent] = central.items
    assert set(sent) == {"kind", "request", "author", "message", "logs"}
    assert (sent["kind"], sent["request"], sent["message"]) == ("help", made["id"], "Le serveur ne démarre plus.")
    assert sent["logs"].endswith("ligne 19999\n") and sent["logs"].startswith("ligne ")  # its end, in whole lines
    assert len(sent["logs"]) <= service.MAX_LOGS
    assert chef.get("/api/help").json()[0]["sent"] is True

    at = "2026-12-20T10:00:00Z"
    central.state["answers"] = [{"request": made["id"], "text": "Redémarrez l'ordinateur.", "at": at},
                                {"request": "inconnue", "text": "?", "at": at}, {"text": "illisible"}]
    service.send_all({})
    [shown] = chef.get("/api/help").json()
    assert (shown["answer"], shown["answered_at"][:10]) == ("Redémarrez l'ordinateur.", "2026-12-20")


def test_without_the_log_nothing_of_it_is_sent_and_a_few_requests_may_wait(chef, central, settings_override, tmp_path):
    connect(chef, central)
    (tmp_path / "server.log").write_text("secret\n", encoding="utf-8")
    settings_override(LOG_FILE=tmp_path / "server.log")
    Link.objects.update(address="http://127.0.0.1:1")
    for _ in range(service.MAX_WAITING_HELP):
        assert ask(chef).status_code == 201
    assert "attendent déjà" in ask(chef).json()["detail"]["message"]
    assert all(o.data["logs"] == "" for o in Outgoing.objects.filter(kind="help"))
