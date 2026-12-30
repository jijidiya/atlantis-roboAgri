import { Link, useParams } from 'react-router-dom';
import { Eye } from 'lucide-react';
import EtatVide from '../components/EtatVide';
import StatusBadge from '../components/StatusBadge';
import { useParcelle } from '../hooks/useParcelles';
import { useMissions } from '../hooks/useMissions';
import { useDecisionCourante } from '../hooks/useDecisions';
import { etatRequete } from '../hooks/etatRequete';
import {
  formaterDateHeure,
  formaterPourcentage,
  formaterSuperficie,
  LIBELLES_STATUT_MISSION,
} from '../utils/formatage';

const ETATS_DECISION = {
  humidite_suffisante: { label: 'Suffisante', classe: 'badge vert' },
  humidite_insuffisante: { label: 'À irriguer', classe: 'badge orange' },
  mesure_invalide: { label: 'Mesure invalide', classe: 'badge rouge' },
};

function progression(mission) {
  const total = mission.etapes.length;
  const faits = mission.etapes.filter((e) => e.statut === 'terminee').length;
  return { faits, total, pct: total ? Math.round((faits / total) * 100) : 0 };
}

// --- Une ligne par zone : elle charge sa propre décision ---------------

function LigneZone({ zone }) {
  const decision = useDecisionCourante(zone.zone_id);
  // 404 = la zone n'a pas encore été analysée : ce n'est pas une panne.
  const sansDecision = decision.isError && decision.error.statut === 404;
  const etat = decision.data ? ETATS_DECISION[decision.data.type_decision] : null;

  let humidite = '…';
  if (decision.isSuccess) humidite = formaterPourcentage(decision.data.humidite_moyenne);
  else if (sansDecision) humidite = '—';
  else if (decision.isError) humidite = 'Indisponible';

  let badgeEtat = <span className="badge">…</span>;
  if (etat) badgeEtat = <span className={etat.classe}>{etat.label}</span>;
  else if (sansDecision) badgeEtat = <span className="badge">Aucune analyse</span>;
  else if (decision.isError) badgeEtat = <span className="badge">Indisponible</span>;

  return (
    <tr>
      <td><strong>{zone.nom}</strong></td>
      <td>{zone.cultures?.length ? zone.cultures.map((c) => c.nom).join(', ') : '—'}</td>
      <td>{formaterSuperficie(zone.superficie)}</td>
      <td>{Number(zone.humidite_minimum)} % – {Number(zone.humidite_maximum)} %</td>
      <td>{humidite}</td>
      <td>{badgeEtat}</td>
      <td>{zone.irrigation_auto_active ? 'Activée' : 'Désactivée'}</td>
    </tr>
  );
}

// --- Page --------------------------------------------------------------

export default function DetailParcelle() {
  const { id } = useParams();
  const parcelleId = Number(id);
  const idValide = Number.isInteger(parcelleId) && parcelleId > 0;

  const parcelle = useParcelle(idValide ? parcelleId : null);
  const missions = useMissions({ parcelle: idValide ? parcelleId : undefined });

  const lienRetour = (
    <p>
      <Link className="bouton-lien" to="/parcelles">← Retour aux parcelles</Link>
    </p>
  );

  if (!idValide) {
    return (
      <div>
        {lienRetour}
        <EtatVide type="erreur" message="Adresse de parcelle invalide." />
      </div>
    );
  }

  const etat = etatRequete(parcelle);
  if (etat === 'chargement') {
    return <EtatVide type="chargement" message="Chargement de la parcelle…" />;
  }
  if (etat === 'erreur') {
    const introuvable = parcelle.error.statut === 404;
    return (
      <div>
        {lienRetour}
        <EtatVide
          type="erreur"
          message={
            introuvable
              ? 'Parcelle introuvable (ou elle appartient à un autre compte).'
              : parcelle.error.message
          }
          onReessayer={introuvable ? undefined : () => parcelle.refetch()}
        />
      </div>
    );
  }
  if (etat === 'vide') {
    return (
      <div>
        {lienRetour}
        <EtatVide message="Aucune donnée pour cette parcelle." />
      </div>
    );
  }

  const p = parcelle.data;
  const zones = p.zones ?? [];
  const nomsCultures = [
    ...new Set(zones.flatMap((z) => (z.cultures ?? []).map((c) => c.nom))),
  ];

  const superficie = Number(p.superficie);
  const enHectares = Number.isFinite(superficie) && superficie > 0
    ? `≈ ${(superficie / 10000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} ha`
    : '';

  const latitude = Number(p.latitude);
  const longitude = Number(p.longitude);
  const aUnePosition =
    p.latitude != null && p.longitude != null &&
    Number.isFinite(latitude) && Number.isFinite(longitude);

  const missionsListe = missions.data ?? [];

  return (
    <div>
      {lienRetour}

      <div className="entete">
        <div>
          <h1>{p.nom}</h1>
          <p className="sous-titre">
            {aUnePosition
              ? `Position : ${latitude.toFixed(5)}, ${longitude.toFixed(5)}`
              : 'Position GPS non renseignée'}
          </p>
        </div>
        <Link className="bouton-lien" to="/missions">Planifier une mission</Link>
      </div>

      <div className="stats">
        <div className="carte">
          <p className="carte-titre">Superficie</p>
          <p className="carte-valeur">{formaterSuperficie(p.superficie)}</p>
          <p className="carte-detail">{enHectares || '—'}</p>
        </div>
        <div className="carte">
          <p className="carte-titre">Zones</p>
          <p className="carte-valeur">{String(zones.length).padStart(2, '0')}</p>
          <p className="carte-detail">dans cette parcelle</p>
        </div>
        <div className="carte">
          <p className="carte-titre">Cultures</p>
          <p className="carte-valeur">{String(nomsCultures.length).padStart(2, '0')}</p>
          <p className="carte-detail">{nomsCultures.join(', ') || 'Aucune culture renseignée'}</p>
        </div>
        <div className="carte">
          <p className="carte-titre">Missions</p>
          <p className="carte-valeur">
            {missions.isLoading ? '…' : String(missionsListe.length).padStart(2, '0')}
          </p>
          <p className="carte-detail">sur cette parcelle</p>
        </div>
      </div>

      <div className="carte" style={{ marginBottom: 16 }}>
        <h2>Zones</h2>
        {zones.length === 0 ? (
          <EtatVide message="Aucune zone dans cette parcelle." />
        ) : (
          <table className="tableau">
            <thead>
              <tr>
                <th>Zone</th>
                <th>Culture</th>
                <th>Surface</th>
                <th>Seuils</th>
                <th>Humidité (dernière analyse)</th>
                <th>Décision</th>
                <th>Irrigation auto</th>
              </tr>
            </thead>
            <tbody>
              {zones.map((z) => (
                <LigneZone key={z.zone_id} zone={z} />
              ))}
            </tbody>
          </table>
        )}
      </div>

      <div className="carte">
        <h2>Missions de la parcelle</h2>
        {missions.isLoading ? (
          <EtatVide type="chargement" />
        ) : missions.isError ? (
          <EtatVide
            type="erreur"
            message={missions.error.message}
            onReessayer={() => missions.refetch()}
          />
        ) : missionsListe.length === 0 ? (
          <EtatVide message="Aucune mission sur cette parcelle." />
        ) : (
          <>
            <table className="tableau">
              <thead>
                <tr>
                  <th>Mission</th>
                  <th>Créée le</th>
                  <th>Progression</th>
                  <th>Statut</th>
                  <th>Détail</th>
                </tr>
              </thead>
              <tbody>
                {missionsListe.slice(0, 10).map((m) => {
                  const { faits, total, pct } = progression(m);
                  return (
                    <tr key={m.mission_id}>
                      <td><strong>MIS-{m.mission_id}</strong></td>
                      <td>{formaterDateHeure(m.date_creation)}</td>
                      <td>{pct} % · {faits} / {total} étapes</td>
                      <td>
                        <StatusBadge statut={LIBELLES_STATUT_MISSION[m.statut] ?? m.statut} />
                      </td>
                      <td>
                        <Link className="bouton-lien" to={`/missions/${m.mission_id}`}>
                          <Eye size={14} />
                          Voir le détail
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {missionsListe.length > 10 && (
              <small style={{ color: '#888' }}>
                10 missions affichées sur {missionsListe.length} (les plus récentes).
              </small>
            )}
          </>
        )}
      </div>
    </div>
  );
}