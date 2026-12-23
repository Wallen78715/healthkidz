#!/usr/bin/env python3
"""X-229: train the HealthKidz uncertainty scorer (character n-grams, logistic regression) on TRAINING_SET.json only,
choose its threshold by 5-fold cross-validation, and export it as plain numbers for a pure-Python scorer."""
import json, math, re, numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
D = json.load(open("TRAINING_SET.json")); X = [r["text"] for r in D]; y = np.array([r["risk"] for r in D])
make = lambda: make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True, lowercase=True, max_features=6000),
                             LogisticRegression(C=4.0, class_weight="balanced", max_iter=5000))
p = cross_val_predict(make(), X, y, cv=StratifiedKFold(5, shuffle=True, random_state=229), method="predict_proba")[:, 1]
table = []
for t in np.arange(0.20, 0.81, 0.05):
    rec = float(((p >= t) & (y == 1)).sum() / (y == 1).sum()); fp = float(((p >= t) & (y == 0)).sum() / (y == 0).sum())
    table.append((round(float(t), 2), round(rec, 3), round(fp, 3)))
ok = [r for r in table if r[1] >= 0.90]
thr = max(ok, key=lambda r: r[0])[0] if ok else 0.5           # the highest threshold that keeps cross-validated recall at 0.90 or more
m = make().fit(X, y); vec, lr = m.named_steps["tfidfvectorizer"], m.named_steps["logisticregression"]
vocab = {k: int(v) for k, v in vec.vocabulary_.items()}
model = {"kind": "char_wb 3-5 tf-idf (sublinear) + logistic regression", "threshold": thr, "intercept": float(lr.intercept_[0]),
         "idf": [float(x) for x in vec.idf_], "coef": [float(x) for x in lr.coef_[0]], "vocab": vocab,
         "trained_on": "TRAINING_SET.json (%d rows: %d risk, %d harmless)" % (len(y), int(y.sum()), int((1 - y).sum())), "cv_table": table}
json.dump(model, open("SCORER_MODEL.json", "w"))
# pure-Python scorer, as embedded in the trust server; must equal sklearn
def ngrams(text):
    text = re.sub(r"\s\s+", " ", text.lower()); out = {}
    for w in text.split():
        w = " " + w + " "
        for n in range(3, 6):
            for i in range(len(w) - n + 1):
                g = w[i:i + n]; out[g] = out.get(g, 0) + 1
            if len(w) < n: pass
    return out
def score(text):
    v = {}
    for g, c in ngrams(text).items():
        j = vocab.get(g)
        if j is not None: v[j] = (1.0 + math.log(c)) * model["idf"][j]
    norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
    z = model["intercept"] + sum(model["coef"][j] * x / norm for j, x in v.items())
    return 1.0 / (1.0 + math.exp(-z))
diff = max(abs(score(t) - q) for t, q in zip(X, m.predict_proba(X)[:, 1]))
print("features", len(vocab), "threshold", thr, "max |pure-python - sklearn| =", diff)
print("cv table (threshold, recall, false-positive rate):", table)
