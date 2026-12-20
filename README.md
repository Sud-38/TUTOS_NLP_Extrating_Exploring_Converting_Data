# NLP Recipes sur data.gov.ma

Implémentation des 3 tutoriels (*Natural Language Processing Recipes*, Kulkarni & Shivananda, chap. 1-3) avec comme **source de données obligatoire** le portail national Open Data du Maroc : https://data.gov.ma/ (API CKAN `https://data.gov.ma/data/api/3/action/`).

| Notebook | Chapitre | Contenu |
|---|---|---|
| `01_extraction_des_donnees.ipynb` | 1 | API, PDF, Word, JSON, HTML, regex, chaînes, web scraping |
| `02_exploration_et_pretraitement.ipynb` | 2 | minuscules, ponctuation, stop words, standardisation, orthographe, tokenisation, stemming, lemmatisation, EDA, pipeline |
| `03_conversion_texte_en_features.ipynb` | 3 | One-Hot, Count, N-grammes, co-occurrence, Hashing, TF-IDF, Word2Vec, fastText |

## Lancer
```bash
pip install -r requirements.txt
jupyter lab        # exécuter les notebooks 01 -> 02 -> 03
```
`datagov.py` contient l'accès à data.gov.ma. Si le portail est injoignable (ou `DATAGOV_OFFLINE=1`), il bascule sur `data/offline_snapshot.json`
(extrait de 20 jeux de données copiés de la page de liste du portail) ; la première cellule de chaque notebook affiche le mode utilisé.
**Les sorties enregistrées dans les notebooks livrés proviennent de ce mode hors-ligne** : relancez-les avec internet pour obtenir les résultats sur le catalogue complet (~760 jeux de données).

## Adaptations par rapport aux PDF
- Twitter/tweepy → API CKAN de data.gov.ma ; PyPDF2 → `pypdf` ; gensim 4 (`vector_size`, `wv.index_to_key`).
- Anglais → français : stop words NLTK `french`, `FrenchStemmer`, `pyspellchecker` (fr), `simplemma` (fr).
- Corrections de petits bugs du code des PDF (standardisation, `Word2Vec.load` pour fastText, virgule manquante…).
