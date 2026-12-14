import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { Activity, Box, Camera, CircleAlert, FlaskConical, Layers3, Pause, Play, RotateCcw, ShieldCheck } from 'lucide-react';
import { apiClient } from './api/apiClient';
import { useTwinStream } from './api/useTwinStream';
import Trends from './components/Trends';
import Lab from './components/Lab';
import { SOP } from './components/solutions';

const Printer = lazy(() => import('./components/Printer3D'));
const faults = { under: 'Under-extrusion', warp: 'Warping', shift: 'Layer shift', string: 'Stringing', spag: 'Spaghetti failure' };
const percent = value => Math.round(value * 100) + '%';

function Risk({ state }) {
  const { risk, recommendations } = state;
  return <article className={'risk ' + risk.level}>
    <div className="line"><h2><ShieldCheck/>Defect risk</h2><span>{risk.used_ml ? 'Random forest + rules' : 'Rules only'}</span></div>
    <div className="score"><strong>{percent(risk.overall)}</strong> {risk.level} risk</div>
    {Object.entries(faults).map(([key, name]) =>
      <div className="meter" key={key}>
        {name}<progress max="1" value={risk.per_defect[key]} aria-label={name}/><b>{percent(risk.per_defect[key])}</b>
      </div>)}
    <div className="advice" role="status">
      <b>{recommendations.length ? 'Recommended action' : risk.level === 'low' ? 'No intervention needed' : 'Review sensor trends'}</b>
      {recommendations[0]?.text || 'All five defect scores are below the warning threshold.'}
      {recommendations.length > 1 && <details><summary>Other recommendations</summary>
        {recommendations.slice(1).map(item => <p key={item.defect}>{item.text}</p>)}</details>}
    </div>
  </article>;
}

function Recovery({ reason, run, disabled, error }) {
  const dialog = useRef(null);
  const steps = SOP[reason.defect] || SOP.error;
  useEffect(() => { dialog.current.showModal(); }, []);
  return <dialog ref={dialog} aria-labelledby="pauseTitle" onCancel={e => e.preventDefault()}>
    <h2><CircleAlert/>Simulation paused automatically</h2>
    <h1 id="pauseTitle">{reason.name} · {percent(reason.risk)}</h1>
    <p>{reason.message}</p><p>{steps.cause}</p>
    <details><summary>Review recovery steps</summary>
      <ol>{steps.steps.map(step => <li key={step.action}><b>{step.action}</b> {step.detail}</li>)}</ol>
    </details>
    {error && <p role="alert">{error}</p>}
    <div className="actions">
      <button disabled={disabled} onClick={() => run(apiClient.resetSimulation)}>Restart job</button>
      <button disabled={disabled} className="primary" onClick={() => run(apiClient.startSimulation)}>Clear fault & resume</button>
    </div>
  </dialog>;
}

export default function App() {
  const { state, history, connection } = useTwinStream();
  const [lab, setLab] = useState(false);
  const [camera, setCamera] = useState(false);
  const [videoError, setVideoError] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const online = connection === 'Connected';
  const disabled = !online || pending;
  const printing = state?.status === 'printing';
  async function run(action) {
    setPending(true);
    setError('');
    try {
      await action();
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(false);
    }
  }
  return <>
    <header><nav>
      <div className="brand"><Layers3/>PrintTwin</div>
      <button aria-pressed={!lab} onClick={() => setLab(false)}><Activity/>Monitor</button>
      <button aria-pressed={lab} onClick={() => setLab(true)}><FlaskConical/>Sensor lab</button>
      <span role="status" className={online ? 'live' : ''}>{connection}</span>
    </nav></header>
    <main>
      {!online && <p role="status">{state ? 'Showing last received values. Controls are unavailable until updates resume.' : 'Waiting for a telemetry sample…'}</p>}
      {error && <p role="alert">{error}</p>}
      {state && <>
        <div className="line job">
          <div><div className="eyebrow">Simulation / Job {String(state.session_id).padStart(3,'0')}</div>
            <h1>{lab ? 'Sensor lab' : 'Print monitor'}</h1></div>
          <div className="completion">
            <div className="line"><b>{state.status}</b> Layer {state.layer} of {state.layer_total} · {percent(state.progress)}</div>
            <progress max="1" value={state.progress} aria-label="Job progress"/>
          </div>
          <div className="actions">
            <button disabled={disabled} onClick={() => {
              if (state.status === 'finished' || window.confirm('Restart this simulation and clear its alerts?')) run(apiClient.resetSimulation);
            }}><RotateCcw/>Restart</button>
            {state.status !== 'finished' && <button disabled={disabled} className="primary"
              onClick={() => run(printing ? apiClient.pauseSimulation : apiClient.startSimulation)}>
              {printing ? <><Pause/>Pause</> : <><Play/>Resume</>}
            </button>}
          </div>
        </div>
        {lab ? <Lab state={state} run={run} disabled={disabled || !printing}/> : <>
          <div className="grid">
            <article className="viewer">
              <div className="line">
                <h2>{camera ? <><Camera/>Chamber</> : <><Box/>Digital twin</>}</h2>
                <div className="switch">
                  <button aria-pressed={!camera} onClick={() => setCamera(false)}>3D view</button>
                  <button aria-pressed={camera} onClick={() => { setVideoError(false); setCamera(true); }}>Camera</button>
                </div>
              </div>
              {camera ? <div className="video">
                {videoError ? <button onClick={() => setVideoError(false)}>Retry camera</button> :
                  <img src="/api/video" alt="Chamber feed" onError={() => setVideoError(true)}/>}
              </div> : <Suspense fallback={<div className="video">Loading model…</div>}><Printer state={state}/></Suspense>}
              <footer>{state.camera_active ? 'Camera input' : 'Synthetic feed'} · {state.demo_detections ? 'YOLO off · demo' : 'YOLO loaded'}
                {state.detections.map((d,i) => <span key={i}> · {d.class} {percent(d.confidence)}</span>)}</footer>
            </article>
            <Risk state={state}/>
          </div>
          <article className="actions scenarios">
            <b>Simulate fault</b>
            {Object.entries(faults).map(([key, name]) =>
              <button key={key} disabled={disabled || !printing} aria-pressed={state.target_fault === key}
                onClick={() => run(() => apiClient.setFault(state.target_fault === key ? null : key))}>{name}</button>)}
            {state.target_fault && <button disabled={disabled} onClick={() => run(() => apiClient.setFault(null))}>Clear fault</button>}
          </article>
        </>}
        <Trends history={history} state={state}/>
        <article><div className="line"><h2><CircleAlert/>Alert history</h2>Current job</div>
          {!state.alerts.length && <p>No alerts recorded for this job.</p>}
          {state.alerts.map(item => <p key={item.ts}><time>{new Date(item.ts*1000).toLocaleTimeString()}</time> · {item.message}</p>)}
        </article>
        {state.auto_paused_reason && <Recovery reason={state.auto_paused_reason} run={run} disabled={disabled} error={error || (!online && connection)}/>}
      </>}
    </main>
  </>;
}
