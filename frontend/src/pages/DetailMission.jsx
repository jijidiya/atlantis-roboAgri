import { useMemo } from 'react';
import { Link, useParams } from 'react-router-dom';
import EtatVide from '../components/EtatVide';
import StatusBadge from '../components/StatusBadge';
import { STATUTS_MISSION_FINAUX } from '../api/config';
import {
  useMission,
  useTerminerMission,
  useInterrompreMission,
} from '../hooks/useMissions';
import { useParcelles } from '../hooks/useParcelles';
import { useMesures } from '../hooks/useMesures';
import { useIncidents } from '../hooks/useIncidents';
import { etatRequete } from '../hooks/etatRequete';
import {
  formaterDateHeure,
  formaterPourcentage,
  LIBELLES_STATUT_MISSION,
  LIBELLES_STATUT_ETAPE,
  LIBELLES_INCIDENT,
} from '../utils/formatage';

const CLASSE_MESURE = {
  valide: 'badge vert',
  invalide: 'badge rouge',
  manquante: 'badge',
};

export default function DetailMission() {
  const { id } = useParams();
  const missionId = Number(id);
  const idValide = Number.isInteger(missionId) && missionId > 0;

  const mission = useMission(idValide ? missionId : null);
  // Actualisation automatique tant que la mission n'est pas dans un statut final.
  const enSuivi =
    Boolean(mission.data) && !STATUTS_MISSION_FINAUX.includes(mission.data.statut);

  const parcelles = useParcelles();
  const mesures = useMesures({
    mission: idValide ? missionId : undefined,
    limite: 100,
    polling: enSuivi,
  });
  const incidents = useIncidents({
    mission: idValide ? missionId : undefined,
    polling: enSuivi,
  });
  const terminer = useTerminerMission(missionId);
  const interrompre = useInterrompreMission(missionId);

  const parcelle = (parcelles.data ?? []).find(
    (p) => p.parcelle_id === mission.data?.parcelle
  );
  const nomsZones = useMemo(
    () => new Map((parcelle?.zones ?? []).map((z) => [z.zone_id, z.nom])),
    [parcelle]
  );

  const mesuresListe = mesures.data?.results ?? [];
  const totalMesures = mesures.data?.count ?? 0;
  const incidentsListe = incidents.data?.results ?? [];

    const lienRetour = (
    <p>
      <Link className="bouton-lien" to="/missions">← Retour aux missions</Link>
    </p>
  );

  if (!idValide) {
    return (
      <div>
        {lienRetour}
        <EtatVide type="erreur" message="Adresse de mission invalide." />
      </div>
    );
  }

  const etat = etatRequete(mission);
  if (etat === 'chargement') {
    return <EtatVide type="chargement" message="Chargement de la mission…" />;
  }
  if (etat === 'erreur') {
    const introuvable = mission.error.statut === 404;
    return (
      <div>
        {lienRetour}
        <EtatVide
          type="erreur"
          message={
            introuvable
              ? 'Mission introuvable (ou elle appartient à un autre compte).'
              : mission.error.message
          }
          onReessayer={introuvable ? undefined : () => mission.refetch()}
        />
      </div>
    );
  }
  if (etat === 'vide') {
    return (
      <div>
        {lienRetour}
        <EtatVide message="Aucune donnée pour cette mission." />
      </div>
    );
  }

  const m = mission.data;
  const etapes = [...m.etapes].sort((a, b) => a.numero_ordre - b.numero_ordre);
  const faits = etapes.filter((e) => e.statut === 'terminee').length;
  const pct = etapes.length ? Math.round((faits / etapes.length) * 100) : 0;
  const enAction = terminer.isPending || interrompre.isPending;
  const nomParcelle = parcelle?.nom ?? `Parcelle #${m.parcelle}`;

  const valides = mesuresListe.filter((x) => x.statut === 'valide').length;
  const ordreParEtape = new Map(etapes.map((e) => [e.etape_id, e.numero_ordre]));

  // Résumé d'une étape à partir des mesures chargées.
  const resumeEtape = (etapeId) => {
    const lignes = mesuresListe.filter((x) => x.etape === etapeId);
    const ok = lignes.filter((x) => x.statut === 'valide' && x.valeur_humidite != null);
    const moyenne = ok.length
      ? ok.reduce((s, x) => s + Number(x.valeur_humidite), 0) / ok.length
      : null;
    return { total: lignes.length, moyenne };
  };

  return (
    <div>
      {lienRetour}

      <div className="entete">
        <div>
          <h1>Mission MIS-{m.mission_id}</h1>
          <p className="sous-titre">Relevé d’humidité · {nomParcelle}</p>
        </div>
        <StatusBadge statut={LIBELLES_STATUT_MISSION[m.statut] ?? m.statut} />
      </div>

      <div className="stats">
        <div className="carte">
          <p className="carte-titre">Progression</p>
          <p className="carte-valeur">{pct} %</p>
          <p className="carte-detail">
            {faits} / {etapes.length} étape(s) terminée(s)
          </p>
        </div>
        <div className="carte">
          <p className="carte-titre">Début</p>
          <p className="carte-valeur">{formaterDateHeure(m.date_debut)}</p>
          <p className="carte-detail">Créée le {formaterDateHeure(m.date_creation)}</p>
        </div>
        <div className="carte">
          <p className="carte-titre">Fin</p>
          <p className="carte-valeur">{formaterDateHeure(m.date_fin)}</p>
          <p className="carte-detail">{m.date_fin ? 'Mission clôturée' : 'Pas encore terminée'}</p>
        </div>
        <div className="carte">
          <p className="carte-titre">Mesures</p>
          <p className="carte-valeur">{mesures.isLoading ? '…' : totalMesures}</p>
          <p className="carte-detail">
            {valides} valide(s) · {mesuresListe.length - valides} invalide(s) ou manquante(s)
          </p>
        </div>
      </div>

      <div className="carte" style={{ marginBottom: 16 }}>
        <div className="barre">
          <div className="barre-remplie" style={{ width: `${pct}%` }} />
        </div>

        {m.statut === 'en_cours' && (
          <div style={{ display: 'flex', gap: 10, marginTop: 12 }}>
            <button className="bouton-petit" onClick={() => terminer.mutate()} disabled={enAction}>
              Terminer
            </button>
            <button className="bouton-petit" onClick={() => interrompre.mutate()} disabled={enAction}>
              Interrompre
            </button>
          </div>
        )}
        {terminer.isError && <p className="erreur">{terminer.error.message}</p>}
        {interrompre.isError && <p className="erreur">{interrompre.error.message}</p>}
        {enSuivi && (
          <small style={{ color: '#888' }}>
            Actualisation automatique tant que la mission n’est pas terminée.
          </small>
        )}
      </div>

      <div className="carte" style={{ marginBottom: 16 }}>
        <h2>Étapes</h2>
        <table className="tableau">
          <thead>
            <tr>
              <th>N°</th>
              <th>Zone</th>
              <th>Statut</th>
              <th>Début</th>
              <th>Fin</th>
              <th>Mesures</th>
              <th>Humidité moyenne</th>
            </tr>
          </thead>
          <tbody>
            {etapes.map((e) => {
              const r = resumeEtape(e.etape_id);
              return (
                <tr key={e.etape_id}>
                  <td>{e.numero_ordre}</td>
                  <td>{nomsZones.get(e.zone) ?? `Zone #${e.zone}`}</td>
                  <td>
                    <StatusBadge statut={LIBELLES_STATUT_ETAPE[e.statut] ?? e.statut} />
                  </td>
                  <td>{formaterDateHeure(e.date_debut)}</td>
                  <td>{formaterDateHeure(e.date_fin)}</td>
                  <td>{mesures.isLoading ? '…' : r.total}</td>
                  <td>{mesures.isLoading ? '…' : formaterPourcentage(r.moyenne)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="carte" style={{ marginBottom: 16 }}>
        <h2>Mesures reçues</h2>
        {mesures.isLoading ? (
          <EtatVide type="chargement" />
        ) : mesures.isError ? (
          <EtatVide
            type="erreur"
            message={mesures.error.message}
            onReessayer={() => mesures.refetch()}
          />
        ) : mesuresListe.length === 0 ? (
          <EtatVide message="Aucune mesure reçue pour cette mission." />
        ) : (
          <>
            <table className="tableau">
              <thead>
                <tr>
                  <th>Étape</th>
                  <th>Zone</th>
                  <th>Point · lecture</th>
                  <th>Humidité</th>
                  <th>Statut</th>
                  <th>Relevé</th>
                </tr>
              </thead>
              <tbody>
                {mesuresListe.slice(0, 20).map((x) => (
                  <tr key={x.mesure_id}>
                    <td>{ordreParEtape.get(x.etape) ?? '—'}</td>
                    <td>{nomsZones.get(x.zone) ?? `Zone #${x.zone}`}</td>
                    <td>P{x.numero_point} · L{x.numero_lecture}</td>
                    <td>
                      {x.valeur_humidite != null ? formaterPourcentage(x.valeur_humidite) : '—'}
                    </td>
                    <td>
                      <span className={CLASSE_MESURE[x.statut] ?? 'badge'}>{x.statut}</span>
                    </td>
                    <td>{formaterDateHeure(x.date_heure_mesure)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <small style={{ color: '#888' }}>
              {Math.min(20, mesuresListe.length)} mesure(s) affichée(s) sur {totalMesures}.
              {totalMesures > mesuresListe.length &&
                ` Les résumés par étape ne portent que sur les ${mesuresListe.length} plus récentes.`}
            </small>
          </>
        )}
      </div>

      <div className="carte">
        <h2>Incidents de la mission</h2>
        {incidents.isLoading ? (
          <EtatVide type="chargement" />
        ) : incidents.isError ? (
          <EtatVide
            type="erreur"
            message={incidents.error.message}
            onReessayer={() => incidents.refetch()}
          />
        ) : incidentsListe.length === 0 ? (
          <EtatVide message="Aucun incident sur cette mission." />
        ) : (
          <table className="tableau">
            <thead>
              <tr>
                <th>Incident</th>
                <th>Type</th>
                <th>Date</th>
                <th>Mesures liées</th>
              </tr>
            </thead>
            <tbody>
              {incidentsListe.map((i) => (
                <tr key={i.incident_id}>
                  <td>INC-{String(i.incident_id).padStart(3, '0')}</td>
                  <td>{LIBELLES_INCIDENT[i.type_incident] ?? i.type_incident}</td>
                  <td>{formaterDateHeure(i.date_incident)}</td>
                  <td>{i.mesures?.length ?? 0}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}