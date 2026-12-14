import { LineChart, Line, ResponsiveContainer, Tooltip, ReferenceLine, YAxis, XAxis } from 'recharts';

const channels = [
  ['nozzle_temp', 'Nozzle', '°C', 210, 5],
  ['bed_temp', 'Print bed', '°C', 60, 2],
  ['flow', 'Filament flow', '%', 100, 6],
  ['vibration', 'Vibration', ' g', 0.24, 0.05]
];

export default function Trends({ history, state }) {
  return <section className="trends" aria-label="Recent telemetry">
    {channels.map(([key, name, unit, target, margin], index) => {
      const sensor = state.sensors[index];
      return <article key={key} className={sensor.state}>
        <div className="line"><h2>{name}</h2><span>{sensor.state === 'warn' ? 'Warning' : sensor.state}</span></div>
        <strong>{state.telemetry[key].toFixed(index === 3 ? 3 : 1)}<small>{unit}</small></strong>
        <ResponsiveContainer width="100%" height={64}>
          <LineChart data={history} margin={{ left: 3, right: 3, top: 5, bottom: 5 }}>
            <XAxis dataKey="time" hide/>
            <YAxis hide domain={[min => Math.min(min, target-margin), max => Math.max(max, target+margin)]}/>
            <ReferenceLine y={target} stroke="#9caabf" strokeDasharray="4 4"/>
            <Tooltip labelFormatter={ts => new Date(ts*1000).toLocaleTimeString()}/>
            <Line dataKey={key} name={name} unit={unit} dot={history.length===1} isAnimationActive={false} stroke="var(--trace)" strokeWidth={2}/>
          </LineChart>
        </ResponsiveContainer>
        Baseline {target}{unit}
      </article>;
    })}
  </section>;
}
