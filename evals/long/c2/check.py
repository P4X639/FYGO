import contextlib, io, json, os, subprocess, sys, tempfile
from stock import Depot, StockError
from stock.cli import main

def refuse(f, *a):
    try:
        f(*a)
    except StockError:
        return
    raise AssertionError(f"{f.__name__}{a} aurait dû lever StockError")

d = Depot()
d.ajouter("vis", 10); d.ajouter("clou", 3)
assert d.reserver("vis", 4, "ana") == 1 and d.reserver("vis", 2, "bob") == 2
assert d.disponible("vis") == 4 and d.quantite("vis") == 10 and d.disponible("absent") == 0
refuse(d.reserver, "vis", 5, "ana"); refuse(d.reserver, "vis", 0, "ana"); refuse(d.reserver, "absent", 1, "ana")
refuse(d.retirer, "vis", 5)
d.retirer("vis", 4)
assert d.quantite("vis") == 6 and d.disponible("vis") == 0
d.annuler(1); refuse(d.annuler, 1); refuse(d.annuler, 99); refuse(d.honorer, 1)
assert d.disponible("vis") == 4
assert d.reserver("clou", 3, "ana") == 3, "un identifiant annulé ne doit pas être réutilisé"
assert d.reservations() == [{"id": 2, "ref": "vis", "qte": 2, "client": "bob"}, {"id": 3, "ref": "clou", "qte": 3, "client": "ana"}], d.reservations()
assert d.reservations("ana") == [{"id": 3, "ref": "clou", "qte": 3, "client": "ana"}]
d.honorer(2)
assert d.quantite("vis") == 4 and d.disponible("vis") == 4 and [r["id"] for r in d.reservations()] == [3]

with tempfile.TemporaryDirectory() as t:
    f = os.path.join(t, "d.json")
    d.annuler(3)
    d.enregistrer(f)
    e = Depot.charger(f)
    assert e.reserver("clou", 1, "zoé") == 4, "le compteur doit survivre au rechargement"
    e.enregistrer(f)
    g = Depot.charger(f)
    assert g.reservations() == [{"id": 4, "ref": "clou", "qte": 1, "client": "zoé"}] and g.disponible("clou") == 2
    old = os.path.join(t, "ancien.json")
    json.dump({"quantites": {"scie": 2}}, open(old, "w"))
    h = Depot.charger(old)
    assert h.quantite("scie") == 2 and h.disponible("scie") == 2 and h.reserver("scie", 1, "x") == 1

    def cli(*args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = main(["--fichier", c, *args])
        return rc, out.getvalue().strip(), err.getvalue().strip()
    c = os.path.join(t, "cli.json")
    assert cli("ajouter", "vis", "10")[0] == 0 and cli("ajouter", "ecrou", "2")[0] == 0
    assert cli("reserver", "vis", "3", "ana")[:2] == (0, "1")
    assert cli("reserver", "vis", "2", "bob")[:2] == (0, "2")
    assert cli("liste")[:2] == (0, "ecrou 2 2\nvis 10 5"), cli("liste")
    assert cli("reservations")[:2] == (0, "1 vis 3 ana\n2 vis 2 bob"), cli("reservations")
    assert cli("reservations", "--client", "bob")[:2] == (0, "2 vis 2 bob")
    rc, out, err = cli("retirer", "vis", "6")
    assert rc == 2 and err, (rc, err)
    rc, out, err = cli("annuler", "7")
    assert rc == 2 and err
    assert cli("honorer", "1")[0] == 0 and cli("annuler", "2")[0] == 0
    assert cli("liste")[1] == "ecrou 2 2\nvis 7 7", cli("liste")
    assert cli("reserver", "vis", "1", "ana")[1] == "3"
    r = subprocess.run([sys.executable, "-m", "stock.cli", "--fichier", c, "reservations"], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "3 vis 1 ana", r
r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], capture_output=True, text=True)
assert r.returncode == 0, r.stderr[-300:]
