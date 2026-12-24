# ROADMAP

## Conferir

- [ ] Tabela 3 da NBR 11682:2009 (FS mínimo por nível de segurança): conferir os valores em `talude/entrada.py`
      (`FS_NBR11682`) contra a norma.
- [x] PLAXIS 2D real, talude de corte (24/12/2026): `exemplo_talude_geometria_unica.json` (1V:1,5H, bermas de 3 m a
      cada 6 m, MC) rodou no PLAXIS 2D 2024.2 em 328 s: ΣMsf = 1,597 (Slide 1,653; manual 1,670), |u| face 27,6 mm,
      recalque da crista 10,1 mm. Faixas escavadas corretas (sem vazio junto à face), lineload na crista e leitura
      dos nós da face funcionando.
- [ ] PLAXIS 2D real: talude natural (Gravity loading) e o exemplo completo com otimizador
      (`exemplo_talude.json`, cerca de 17 casos). Cada caso grava uns 435 MB (.p2dxdat): precisa de ~8 GB livres no
      disco C: (em 24/12/2026 havia 3,7 GB).

## Próximos passos

- [ ] Superfícies não circulares também no cálculo manual (Janbu / Spencer com busca), para conferir a busca
      não circular do Slide.
- [ ] NA na situação inicial do corte (antes de escavar) no PLAXIS e fluxo (Groundwater flow).
- [ ] Sismo (coeficiente sísmico horizontal) e poropressão por r_u.
- [ ] Bermas com larguras diferentes e altura de trecho diferente por camada.
- [ ] Drenos sub-horizontais como alternativa (rebaixamento do NA), ainda sem contenção estrutural.
- [ ] Memória de geometrias específicas escolhidas na tela (como no app da cortina).
