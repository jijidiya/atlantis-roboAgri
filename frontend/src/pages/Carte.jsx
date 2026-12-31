import { Fragment, useEffect, useMemo, useState } from 'react'
import {
  CircleMarker,
  GeoJSON,
  MapContainer,
  TileLayer,
  Tooltip,
  useMap,
} from 'react-leaflet'
import 'leaflet/dist/leaflet.css'
import EtatVide from '../components/EtatVide'
import { useParcelles } from '../hooks/useParcelles'
import { useMesuresRecentes } from '../hooks/useMesures'
import { etatRequete } from '../hooks/etatRequete'
import { etatZone, formaterPourcentage, humiditeParZone } from '../utils/formatage'

const CENTRE_PAR_DEFAUT = [-4.32, 15.31] // Kinshasa, tant qu'aucune donnée n'est chargée
const VERT = '#1f6b43'
const ROUGE = '#c44a3b'
const GRIS = '#8a8f98'

// Couleur d'une zone à partir de l'état calculé par etatZone().
function couleurEtat(etat) {
  if (etat.classe.includes('vert')) return VERT
  if (etat.classe.includes('rouge')) return ROUGE
  return GRIS
}

// Position [latitude, longitude] d'une parcelle, ou null si elle n'est pas renseignée.
function positionParcelle(p) {
  if (p.latitude == null || p.longitude == null) return null
  const lat = Number(p.latitude)
  const lon = Number(p.longitude)
  return Number.isFinite(lat) && Number.isFinite(lon) ? [lat, lon] : null
}

// Seuls les polygones sont dessinés (pas de points ni de lignes).
function contourValide(geometrie) {
  return (
    (geometrie?.type === 'Polygon' || geometrie?.type === 'MultiPolygon') &&
    Array.isArray(geometrie.coordinates)
  )
}

// GeoJSON stocke [longitude, latitude] ; Leaflet attend [latitude, longitude].
function pointsContour(geometrie) {
  const aplatir = (c) => (typeof c[0] === 'number' ? [c] : c.flatMap(aplatir))
  return aplatir(geometrie.coordinates).map(([lon, lat]) => [lat, lon])
}

// Recadre la carte sur une liste de points [latitude, longitude].
function AjusterVue({ cible }) {
  const map = useMap()
  useEffect(() => {
    if (cible.length === 0) return
    if (cible.length === 1) {
      map.setView(cible[0], 16)
    } else {
      map.fitBounds(cible, { padding: [30, 30], maxZoom: 18 })
    }
  }, [map, cible])
  return null
}

export default function Carte() {
  const parcellesQuery = useParcelles()
  // 100 = maximum accepté par le backend pour une page de mesures.
  const mesuresQuery = useMesuresRecentes({ limite: 100 })
  const [recherche, setRecherche] = useState('')
  const [choisieId, setChoisieId] = useState(null)

  const etat = etatRequete(parcellesQuery)

  const humidites = useMemo(
    () => humiditeParZone(mesuresQuery.data?.results ?? []),
    [mesuresQuery.data]
  )

  const visibles = useMemo(() => {
    const terme = recherche.trim().toLowerCase()
    return (parcellesQuery.data ?? []).filter(
      (p) =>
        !terme ||
        p.nom.toLowerCase().includes(terme) ||
        (p.zones ?? []).some((z) => z.nom.toLowerCase().includes(terme))
    )
  }, [parcellesQuery.data, recherche])

  const choisie = visibles.find((p) => p.parcelle_id === choisieId) ?? null

  // Points sur lesquels la carte se cadre : la parcelle choisie, sinon toutes les visibles.
  const cible = useMemo(() => {
    const source = choisie ? [choisie] : visibles
    const points = []
    for (const p of source) {
      const pos = positionParcelle(p)
      if (pos) points.push(pos)
      for (const z of p.zones ?? []) {
        if (contourValide(z.geometrie_zone)) points.push(...pointsContour(z.geometrie_zone))
      }
    }
    return points
  }, [choisie, visibles])

  const toutesZones = (parcellesQuery.data ?? []).flatMap((p) => p.zones ?? [])
  const sansContour = toutesZones.filter((z) => !contourValide(z.geometrie_zone)).length

  if (etat === 'chargement') {
    return <EtatVide type="chargement" message="Chargement de la carte…" />
  }
  if (etat === 'erreur') {
    return (
      <EtatVide
        type="erreur"
        message={`Impossible de charger les parcelles. ${parcellesQuery.error.message}`}
        onReessayer={() => parcellesQuery.refetch()}
      />
    )
  }
  if (etat === 'vide') {
    return <EtatVide message="Aucune parcelle à afficher sur la carte." />
  }

  return (
    <div>
      <div className="entete">
        <div>
          <h1>Carte des parcelles</h1>
          <p className="sous-titre">
            Visualisez vos parcelles et l'état d'humidité de chaque zone.
          </p>
        </div>
        {choisie && (
          <button className="bouton" onClick={() => setChoisieId(null)}>
            Voir toutes les parcelles
          </button>
        )}
      </div>

      {mesuresQuery.isError && (
        <p className="erreur">Humidité indisponible : {mesuresQuery.error.message}</p>
      )}

      <div className="carte-layout">
        <div className="carte">
          <input
            className="recherche"
            placeholder="Rechercher une parcelle ou une zone…"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
          />

          <MapContainer
            center={CENTRE_PAR_DEFAUT}
            zoom={9}
            scrollWheelZoom
            className="carte-leaflet"
          >
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            <AjusterVue cible={cible} />

            {visibles.map((p) => {
              const pos = positionParcelle(p)
              const selectionnee = choisie?.parcelle_id === p.parcelle_id
              return (
                <Fragment key={p.parcelle_id}>
                  {pos && (
                    <CircleMarker
                      center={pos}
                      radius={selectionnee ? 12 : 9}
                      pathOptions={{
                        color: '#ffffff',
                        weight: 2,
                        fillColor: VERT,
                        fillOpacity: 0.9,
                      }}
                      eventHandlers={{ click: () => setChoisieId(p.parcelle_id) }}
                    >
                      <Tooltip>{p.nom}</Tooltip>
                    </CircleMarker>
                  )}

                  {(p.zones ?? [])
                    .filter((z) => contourValide(z.geometrie_zone))
                    .map((z) => {
                      const etatZ = etatZone(humidites.get(z.zone_id), z)
                      const couleur = couleurEtat(etatZ)
                      return (
                        <GeoJSON
                          key={`${z.zone_id}-${couleur}-${selectionnee}-${JSON.stringify(z.geometrie_zone)}`}
                          data={z.geometrie_zone}
                          style={{
                            color: couleur,
                            weight: selectionnee ? 4 : 2,
                            fillColor: couleur,
                            fillOpacity: selectionnee ? 0.45 : 0.25,
                          }}
                          eventHandlers={{ click: () => setChoisieId(p.parcelle_id) }}
                          onEachFeature={(_, layer) => {
                            // textContent : le nom d'une zone ne doit jamais être interprété comme du HTML.
                            const info = document.createElement('div')
                            info.textContent = `${z.nom} · ${etatZ.label}`
                            layer.bindTooltip(info, { sticky: true })
                          }}
                        />
                      )
                    })}
                </Fragment>
              )
            })}
          </MapContainer>

          <div className="legende">
            <span><i style={{ background: VERT }} /> Parcelle · zone optimale</span>
            <span><i style={{ background: ROUGE }} /> Zone sèche ou trop humide</span>
            <span><i style={{ background: GRIS }} /> Aucune mesure récente</span>
          </div>
          {sansContour > 0 && (
            <small style={{ color: '#888' }}>
              {sansContour} zone(s) sur {toutesZones.length} n'ont pas de contour enregistré :
              elles ne sont pas dessinées (leur parcelle reste visible par son point).
            </small>
          )}
          <small style={{ color: '#888', display: 'block' }}>
            Fond de carte OpenStreetMap : connexion internet nécessaire.
          </small>
        </div>

        <div>
          <div className="carte" style={{ marginBottom: 16 }}>
            <h2>Parcelles ({visibles.length})</h2>
            {visibles.length === 0 && <p>Aucune parcelle trouvée.</p>}
            {visibles.map((p) => (
              <div
                key={p.parcelle_id}
                className={
                  choisie?.parcelle_id === p.parcelle_id ? 'ligne-zone choisie' : 'ligne-zone'
                }
                role="button"
                tabIndex={0}
                onClick={() => setChoisieId(p.parcelle_id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') setChoisieId(p.parcelle_id)
                }}
                style={{ cursor: 'pointer' }}
              >
                <span>
                  {p.nom}
                  {!positionParcelle(p) && <small> · position non renseignée</small>}
                </span>
                <strong>{(p.zones ?? []).length} zone(s)</strong>
              </div>
            ))}
          </div>

          {choisie && (
            <div className="carte">
              <h2>Zones de {choisie.nom}</h2>
              {(choisie.zones ?? []).length === 0 && <p>Aucune zone dans cette parcelle.</p>}
              {(choisie.zones ?? []).map((z) => {
                const h = humidites.get(z.zone_id)
                const etatZ = etatZone(h, z)
                return (
                  <div className="ligne-zone" key={z.zone_id}>
                    <span>
                      {z.nom}
                      {!contourValide(z.geometrie_zone) && <small> · sans contour</small>}
                    </span>
                    <span>
                      <strong>{formaterPourcentage(h)}</strong>{' '}
                      <span className={etatZ.classe}>{etatZ.label}</span>
                    </span>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}