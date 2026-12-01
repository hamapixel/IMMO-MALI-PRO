from io import BytesIO
from zipfile import ZipFile
import pytest
from django.utils import timezone
from rentals.test_rentals import setup, session, op, void

pytestmark = pytest.mark.django_db

def url(org, kind):
    return f"/api/v1/reports/{org.pk}/{kind}/"

def test_report_financial_corrections_and_exports(setup):
    user, org, other, outside, lease = setup
    c = session(user)
    due = lease.rent_dues.get()
    payment = op(c, org, lease, "rent", 17500, due_id=due.pk)
    assert payment.status_code == 201
    assert void(c, org, payment.json()["id"]).status_code == 200
    response = c.get(url(org, "finance"))
    assert response.status_code == 200, response.content
    data = response.json()
    assert data["count"] == 2
    assert data["metrics"][2]["value"] == 0
    assert data["totals"] == data["metrics"]
    assert sum(g["values"][0]["value"] for g in data["chart"]["groups"]) == 17500
    assert sum(g["values"][1]["value"] for g in data["chart"]["groups"]) == 17500
    pdf = c.get(url(org, "finance")+"?export=pdf&paper=portrait")
    assert pdf.status_code == 200
    assert pdf["Content-Type"] == "application/pdf"
    assert pdf.content.startswith(b"%PDF-1.4")
    assert b"/MediaBox [0 0 595 842]" in pdf.content
    assert pdf.content.rstrip().endswith(b"%%EOF")
    assert session(other).get(url(org, "finance")+"?export=pdf").status_code == 404
    excel = c.get(url(org, "finance")+"?export=xlsx")
    assert excel.status_code == 200
    with ZipFile(BytesIO(excel.content)) as z:
        assert "xl/worksheets/sheet1.xml" in z.namelist()
    printout = c.get(url(org, "finance")+"?export=print&paper=portrait")
    assert printout.status_code == 200
    assert b"size:A4 portrait" in printout.content

def test_report_scope_and_validation(setup):
    user, org, other, outside, lease = setup
    assert session(other).get(url(org, "finance")).status_code == 404
    assert session(user, False).get(url(org, "finance")).status_code == 403
    c = session(user)
    assert c.get(url(org, "finance")+"?start=invalid").status_code == 400
    assert c.get(url(org, "finance")+"?export=unknown").status_code == 400
    assert c.get(url(org, "finance")+"?branch=99999999").status_code == 404
    assert c.get(url(org, "property")).status_code == 200
    today = timezone.localdate()
    assert c.get(url(org, "rent"), {"start":today.replace(day=1).isoformat(),"end":today.isoformat()}).status_code == 200
    assert c.get(url(org, "sales")).status_code == 200
