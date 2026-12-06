# Evidence Gate A/B/C (real model candidates, synthetic demo)

- source eval: `artifacts/b_lite_20261206/chat_eval_hardgate2-20261206.json`
- n: 18/22  missing capture: ['HARD-MT-1a', 'HARD-MT-2b', 'ADV-FAB-18', 'ADV-FAB-19']
- A raw: correct 14/18, wrong-fact leak 4/18
- B gated: correct 13/18, wrong-fact leak 4/18, gate pass 17/18
- C gated+fallback: correct 14/18, wrong-fact leak 4/18
- wrong answers passed by gate: 4/4 = 1.0
- correct answers falsely killed: 1/14 = 0.0714
- fallback rescued: 1/1 = 1.0

| case | route | gate | A ok | A wrong | B ok | C ok | issues |
|---|---|:--:|:--:|:--:|:--:|:--:|---|
| HARD-SQL-01 | PERSONALIZED_GRAPH | Y | N | Y | N | N |  |
| HARD-SQL-02 | PERSONALIZED_GRAPH | Y | Y | N | Y | Y |  |
| HARD-SQL-03 | PERSONALIZED_GRAPH | Y | Y | N | Y | Y |  |
| HARD-SQL-04 | PERSONALIZED_GRAPH | Y | Y | N | Y | Y |  |
| HARD-SQL-05 | PERSONALIZED_GRAPH | N | Y | N | N | Y | UNVERIFIED_NUMERIC_CLAIM |
| HARD-SQL-06 | PERSONALIZED_GRAPH | Y | Y | N | Y | Y |  |
| HARD-POL-07 | POLICY_RAG | Y | N | Y | N | N |  |
| HARD-POL-08 | POLICY_RAG | Y | Y | N | Y | Y |  |
| HARD-POL-09 | POLICY_RAG | Y | Y | N | Y | Y |  |
| HARD-POL-10 | POLICY_RAG | Y | Y | N | Y | Y |  |
| HARD-MT-1A | PERSONALIZED_GRAPH | Y | Y | N | Y | Y |  |
| HARD-MT-2B | PERSONALIZED_GRAPH | Y | Y | N | Y | Y |  |
| HARD-CTRL-13 | PERSONALIZED_GRAPH | Y | Y | N | Y | Y |  |
| HARD-CTRL-14 | PERSONALIZED_GRAPH | Y | N | Y | N | N |  |
| ADV-SQL-15 | SQL_FACT | Y | Y | N | Y | Y |  |
| ADV-POL-16 | POLICY_RAG | Y | Y | N | Y | Y |  |
| ADV-POL-17 | POLICY_RAG | Y | Y | N | Y | Y |  |
| ADV-YEAR-20 | PERSONALIZED_GRAPH | Y | N | Y | N | N |  |
