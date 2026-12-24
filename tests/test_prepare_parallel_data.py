import json
import pytest
from research.prepare_parallel_data import prepare_parallel_data

def _manifest(path, license_name="CC-BY-4.0", **overrides):
    source={"source_id":"fixture","title":"Synthetic test fixture","url":"https://example.org/fixture",
      "license":license_name,"license_url":"https://creativecommons.org/licenses/by/4.0/",
      "attribution":"Synthetic fixture; not real corpus data.","reviewed_for_ml":True,
      "commercial_use_allowed":True,"privacy_reviewed":True,"contains_personal_data":False}
    source.update(overrides)
    path.write_text(json.dumps({"schema_version":1,"sources":[source]}),encoding="utf-8")
    return path

def _tsv(path, rows):
    path.write_text("source_id\tdocument_id\ten\thi\n"+"\n".join("\t".join(r) for r in rows)+"\n",encoding="utf-8")
    return path

def test_prepare_pairs_and_document_split(tmp_path):
    m=_manifest(tmp_path/"sources.json")
    t=_tsv(tmp_path/"pairs.tsv",[
      ("fixture","doc-a","Mahatma Gandhi","महात्मा गांधी"),
      ("fixture","doc-b","Good morning","सुप्रभात"),
      ("fixture","doc-c","Thank you","धन्यवाद"),
      ("fixture","doc-d","India is a country","भारत एक देश है")])
    report=prepare_parallel_data(t,m,tmp_path/"out",validation_ratio=.25,seed=3)
    assert report["valid_unique_pairs"]==4 and report["train_pairs"]>0 and report["validation_pairs"]>0
    assert report["training_eligible"] is True and len(report["dataset_sha256"])==64
    assert "महात्मा गांधी" in (tmp_path/"out/train.jsonl").read_text(encoding="utf-8")+(tmp_path/"out/validation.jsonl").read_text(encoding="utf-8")
    assert "Translate English to Hindi." in (tmp_path/"out/train.txt").read_text(encoding="utf-8")

def test_rejects_noncommercial_license(tmp_path):
    m=_manifest(tmp_path/"sources.json","CC-BY-NC-4.0")
    t=_tsv(tmp_path/"pairs.tsv",[("fixture","a","Mahatma Gandhi","महात्मा गांधी"),("fixture","b","Good morning","सुप्रभात")])
    with pytest.raises(ValueError,match="license not approved"): prepare_parallel_data(t,m,tmp_path/"out")

def test_rejects_missing_commercial_rights(tmp_path):
    m=_manifest(tmp_path/"sources.json",commercial_use_allowed=False)
    t=_tsv(tmp_path/"pairs.tsv",[("fixture","a","Mahatma Gandhi","महात्मा गांधी"),("fixture","b","Good morning","सुप्रभात")])
    with pytest.raises(ValueError,match="commercial_use_allowed"): prepare_parallel_data(t,m,tmp_path/"out")

def test_rejects_unknown_source(tmp_path):
    m=_manifest(tmp_path/"sources.json")
    t=_tsv(tmp_path/"pairs.tsv",[("unknown","a","Mahatma Gandhi","महात्मा गांधी"),("unknown","b","Good morning","सुप्रभात")])
    with pytest.raises(ValueError,match="unknown or unreviewed"): prepare_parallel_data(t,m,tmp_path/"out")

def test_filters_bad_script_and_duplicates(tmp_path):
    m=_manifest(tmp_path/"sources.json")
    t=_tsv(tmp_path/"pairs.tsv",[
      ("fixture","a","Mahatma Gandhi","महात्मा गांधी"),("fixture","b","Mahatma Gandhi","महात्मा गांधी"),
      ("fixture","c","Good morning","Good morning"),("fixture","d","Thank you","धन्यवाद")])
    report=prepare_parallel_data(t,m,tmp_path/"out")
    assert report["valid_unique_pairs"]==2
    assert report["rejected"]["duplicate_pair"]==1 and report["rejected"]["hindi_script"]==1

def test_rejects_single_document_group(tmp_path):
    m=_manifest(tmp_path/"sources.json")
    t=_tsv(tmp_path/"pairs.tsv",[("fixture","same","Mahatma Gandhi","महात्मा गांधी"),("fixture","same","Good morning","सुप्रभात")])
    with pytest.raises(ValueError,match="distinct document_id groups"): prepare_parallel_data(t,m,tmp_path/"out")


def test_rejects_non_object_manifest(tmp_path):
    m=tmp_path/"sources.json"
    m.write_text("[]",encoding="utf-8")
    t=_tsv(tmp_path/"pairs.tsv",[
      ("fixture","doc-a","Mahatma Gandhi","महात्मा गांधी"),
      ("fixture","doc-b","Good morning","सुप्रभात")])
    with pytest.raises(ValueError,match="JSON object"):
        prepare_parallel_data(t,m,tmp_path/"out")


@pytest.mark.parametrize("bad_url", ["https://", "https:// user@example.org/data", "http://example.org/data"])
def test_rejects_malformed_or_non_https_source_urls(tmp_path,bad_url):
    m=_manifest(tmp_path/"sources.json",url=bad_url)
    t=_tsv(tmp_path/"pairs.tsv",[
      ("fixture","doc-a","Mahatma Gandhi","महात्मा गांधी"),
      ("fixture","doc-b","Good morning","सुप्रभात")])
    with pytest.raises(ValueError,match="valid HTTPS URL"):
        prepare_parallel_data(t,m,tmp_path/"out")


def test_document_group_never_crosses_train_validation_split(tmp_path):
    m=_manifest(tmp_path/"sources.json")
    t=_tsv(tmp_path/"pairs.tsv",[
      ("fixture","shared-doc","Mahatma Gandhi","महात्मा गांधी"),
      ("fixture","shared-doc","Good morning","सुप्रभात"),
      ("fixture","other-doc","Thank you","धन्यवाद"),
      ("fixture","third-doc","India is a country","भारत एक देश है")])
    out=tmp_path/"out"
    report=prepare_parallel_data(t,m,out,validation_ratio=.25,seed=11)
    train={row["document_id"] for row in map(json.loads,(out/"train.jsonl").read_text(encoding="utf-8").splitlines())}
    validation={row["document_id"] for row in map(json.loads,(out/"validation.jsonl").read_text(encoding="utf-8").splitlines())}
    assert train.isdisjoint(validation)
    assert report["document_groups_total"]==3
