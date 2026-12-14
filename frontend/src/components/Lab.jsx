import { useEffect, useState } from 'react';
import { apiClient } from '../api/apiClient';

export default function Lab({ state, run, disabled }) {
  const [catalog, setCatalog] = useState([]);
  const [index, setIndex] = useState(0);
  const [failed, setFailed] = useState(false);
  function load() {
    setFailed(false);
    apiClient.getSensorsCatalog().then(setCatalog).catch(() => setFailed(true));
  }
  useEffect(load, []);
  if (failed) return <button onClick={load}>Retry loading sensor catalog</button>;
  const sensor = catalog[index];
  if (!sensor) return <p>Loading sensors…</p>;
  return <article>
    <div className="actions">
      {catalog.map((item, i) => <button key={item.sensor_id} aria-pressed={i === index}
        onClick={() => setIndex(i)}>{item.sensor_id}</button>)}
      {state.target_fault && <button disabled={disabled} onClick={() => run(() => apiClient.setSensorDefect(null))}>Clear fault</button>}
    </div>
    <h1>{sensor.name}</h1>
    <p>{sensor.type} · {sensor.mount_location}</p>
    <p>Reference range · {sensor.normal_range}</p>
    {sensor.sensor_id === 'camera' && state.camera_active && <p>Camera scenarios use the synthetic feed.</p>}
    {sensor.defect_modes.map(mode =>
      <div className="scenario" key={mode.id}>
        <div className="line"><h2>{mode.title}</h2>
          <button disabled={disabled || (sensor.sensor_id === 'camera' && state.camera_active)}
            aria-pressed={state.target_fault === mode.id}
            onClick={() => run(() => apiClient.setSensorDefect(state.target_fault === mode.id ? null : mode.id))}>
            {state.target_fault === mode.id ? 'Stop scenario' : 'Run scenario'}
          </button>
        </div>
        <p>{mode.telemetry_signature}</p>
        <details><summary>Impact and response</summary>
          <p>{mode.severity_impact}</p><p>{mode.root_cause}</p><p>{mode.countermeasure}</p>
        </details>
      </div>)}
  </article>;
}
