-- Gli obiettivi di Parterre in Plausible, che nella versione gratuita non ha un comando per crearli. I nomi sono quelli di landing.js e conta.js. Si può rilanciare: aggiunge solo ciò che manca.
--   docker exec -i plausible_db psql -v ON_ERROR_STOP=1 -U postgres -d plausible_db < server/obiettivi.sql
begin;
insert into goals (site_id, event_name, page_path, display_name, inserted_at, updated_at)
select s.id, g.evento, g.pagina, coalesce(g.evento, 'Visit ' || g.pagina), now(), now()
from sites s, (values
  ('Landing: arrivo in fondo', null), ('Landing: entra nel forum', null), ('Iscrizione: inizio', null), ('Iscrizione: riuscita', null), ('Computer Club: apri', null),
  ('Landing: vista', null), ('Landing: scena', null), ('Landing: link in fondo', null), ('Iscrizione: errore', null), ('Forum: primo messaggio', null)) g(evento, pagina)
where s.domain = 'forum.stellakamikaze.org'
on conflict do nothing;
update sites set allowed_event_props = (select array_agg(distinct x) from unnest(coalesce(allowed_event_props, '{}') || '{da,progetto,scena,campo,link}'::varchar[]) x) where domain = 'forum.stellakamikaze.org';
select g.id, g.display_name, g.event_name, g.page_path, s.allowed_event_props from goals g join sites s on s.id = g.site_id where s.domain = 'forum.stellakamikaze.org' order by g.id;
commit;
