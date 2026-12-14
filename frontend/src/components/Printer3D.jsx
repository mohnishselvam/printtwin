import React, { useRef, useState, useMemo } from 'react';
import { Canvas, useFrame } from '@react-three/fiber';
import { OrbitControls, PerspectiveCamera, Html } from '@react-three/drei';

import { RotateCw, RefreshCw, ZoomIn, Eye, Crosshair } from 'lucide-react';

// Single Sensor Marker Sphere on the 3D model with pulsing halo and tooltip
function SensorMarker({ position, state, name, riskPct }) {
  const meshRef = useRef();
  const haloRef = useRef();
  const [hovered, setHovered] = useState(false);

  useFrame(({ clock }) => {
    if (!meshRef.current) return;
    const t = clock.getElapsedTime();

    if (state === 'alarm') {

      const blink = Math.sin(t * 4) > 0;
      meshRef.current.material.color.set(blink ? '#ef4444' : '#450a0a');
      meshRef.current.material.emissive.set(blink ? '#ef4444' : '#000000');
      meshRef.current.material.emissiveIntensity = blink ? 2.0 : 0.0;

      if (haloRef.current) {
        haloRef.current.visible = true;
        const scale = 1.0 + 0.6 * Math.sin(t * 4);
        haloRef.current.scale.set(scale, scale, scale);
      }
    } else if (state === 'warn') {
      meshRef.current.material.color.set('#f59e0b');
      meshRef.current.material.emissive.set('#78350f');
      meshRef.current.material.emissiveIntensity = 0.6;
      if (haloRef.current) haloRef.current.visible = false;
    } else {
      // ok: teal
      meshRef.current.material.color.set('#62ebc0');
      meshRef.current.material.emissive.set('#083344');
      meshRef.current.material.emissiveIntensity = 0.3;
      if (haloRef.current) haloRef.current.visible = false;
    }
  });

  return (
    <group position={position}>
      {/* Sensor core sphere */}
      <mesh
        ref={meshRef}
        onPointerOver={() => setHovered(true)}
        onPointerOut={() => setHovered(false)}
      >
        <sphereGeometry args={[0.11, 20, 20]} />
        <meshStandardMaterial roughness={0.2} metalness={0.8} />
      </mesh>

      {/* Pulsing alarm halo */}
      <mesh ref={haloRef} visible={false}>
        <sphereGeometry args={[0.36, 16, 16]} />
        <meshBasicMaterial color="#ef4444" transparent opacity={0.35} />
      </mesh>

      {/* Tooltip badge */}
      {(hovered || state === 'alarm') && (
        <Html distanceFactor={10} position={[0, 0.35, 0]}>
          <div style={{
            background: state === 'alarm' ? 'rgba(239, 68, 68, 0.95)' : 'rgba(14, 20, 32, 0.92)',
            color: '#fff',
            padding: '3px 8px',
            borderRadius: '5px',
            fontSize: '11px',
            fontWeight: 700,
            whiteSpace: 'nowrap',
            pointerEvents: 'none',
            boxShadow: '0 2px 8px rgba(0,0,0,0.5)',
            border: `1px solid ${state === 'alarm' ? '#ef4444' : '#62ebc0'}`
          }}>
            {name}: {Math.round((riskPct || 0) * 100)}% ({state.toUpperCase()})
          </div>
        </Html>
      )}
    </group>
  );
}

// 3D Model Scene Assembly
function PrinterScene({ state }) {
  const layer = state?.layer || 1;
  const totalLayers = state?.layer_total || 24;
  const faultActive = state?.fault_active;
  const sensors = state?.sensors || [];

  const sensorMap = useMemo(() => {
    const map = {};
    sensors.forEach((s) => {
      map[s.id] = s;
    });
    return map;
  }, [sensors]);

  const head = useRef();
  useFrame(({ clock }) => {
    if (head.current && state.status === 'printing') {
      head.current.position.x = Math.sin(clock.elapsedTime * 2.2) * 0.53;
    }
  });
  const layerHeight = 2.04 / totalLayers;
  const gantryY = -0.36 + layer * layerHeight;

  return (
    <group position={[0, -0.6, 0]}>
      {/* Base Chassis */}
      <mesh position={[0, -1.2, 0]}>
        <boxGeometry args={[4.4, 0.45, 4.2]} />
        <meshStandardMaterial color="#293951" roughness={0.3} metalness={0.45} />
      </mesh>

      {[-1,1].map(side => <group key={side}>
        <mesh position={[side*1.52,0.87,-0.04]}>
          <cylinderGeometry args={[0.046,0.046,3.65,16]}/>
          <meshStandardMaterial color="#ccdbed"/>
        </mesh>
        <mesh position={[side*1.75,0.8,0.15]}>
          <boxGeometry args={[0.08,3.92,0.025]}/>
          <meshStandardMaterial color="#192437"/>
        </mesh>
        <mesh position={[0.8+side*0.22,3.45,0]} rotation={[0,0,Math.PI/2]}>
          <cylinderGeometry args={[0.61,0.61,0.055,48]}/>
          <meshStandardMaterial color="#54657c"/>
        </mesh>
        <mesh position={[side*1.63,-1.48,1.55]}>
          <boxGeometry args={[0.6,0.14,0.56]}/>
          <meshStandardMaterial color="#131c29"/>
        </mesh>
      </group>)}
      <mesh position={[1.25,-1.19,2.11]}>
        <boxGeometry args={[0.87,0.21,0.035]}/>
        <meshBasicMaterial color="#478bfa"/>
      </mesh>
      {Array.from({length:10}, (_,i) => <mesh key={i} position={[-1.8+i*0.12,-1.2,2.11]}>
        <boxGeometry args={[0.055,0.24,0.025]}/>
        <meshBasicMaterial color="#09101b"/>
      </mesh>)}
      <gridHelper args={[2.72,16,'#8394ae','#465a74']} position={[0,-0.805,0]}/>
      {/* Heated Bed Plate */}
      <mesh position={[0, -0.9, 0]}>
        <boxGeometry args={[3.0, 0.14, 3.0]} />
        <meshStandardMaterial color="#1e293b" roughness={0.4} metalness={0.6} />
      </mesh>
      {/* Textured PEI Build Surface */}
      <mesh position={[0, -0.82, 0]}>
        <boxGeometry args={[2.75, 0.02, 2.75]} />
        <meshStandardMaterial color="#0b0f19" roughness={0.9} />
      </mesh>

      {/* Z-Axis Vertical Aluminum Extrusions */}
      <mesh position={[-1.75, 0.8, 0]}>
        <boxGeometry args={[0.28, 4.0, 0.28]} />
        <meshStandardMaterial color="#8394ae" metalness={0.44} roughness={0.15} />
      </mesh>
      <mesh position={[1.75, 0.8, 0]}>
        <boxGeometry args={[0.28, 4.0, 0.28]} />
        <meshStandardMaterial color="#8394ae" metalness={0.44} roughness={0.15} />
      </mesh>

      {/* Top Crossbeam */}
      <mesh position={[0, 2.8, 0]}>
        <boxGeometry args={[3.78, 0.28, 0.28]} />
        <meshStandardMaterial color="#8394ae" metalness={0.44} roughness={0.15} />
      </mesh>

      {/* Filament Spool on Top Crossbeam */}
      <group position={[0.8, 3.45, 0]}>
        <mesh rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.55, 0.55, 0.38, 24]} />
          <meshStandardMaterial color="#3979ff" roughness={0.4} metalness={0.2} />
        </mesh>
        <mesh rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.22, 0.22, 0.42, 24]} />
          <meshStandardMaterial color="#080b11" />
        </mesh>
      </group>

      {/* SENSOR 3: Filament Flow Sensor near Spool Feeder */}
      <SensorMarker
        position={[0.15, 3.25, 0.2]}
        state={sensorMap['flow']?.state || 'ok'}
        name="Filament Flow Sensor"
        riskPct={sensorMap['flow']?.risk}
      />

      {/* Moving X/Z Gantry Rail */}
      <group position={[0, gantryY, 0]}>
        <mesh position={[0, 0, 0]}>
          <boxGeometry args={[3.6, 0.2, 0.2]} />
          <meshStandardMaterial color="#475569" metalness={0.45} roughness={0.25} />
        </mesh>

        {/* Moving Printhead Extruder Carriage */}
        <group ref={head} position={[0, 0, 0.18]}>
          <mesh position={[0,0.04,0.25]}>
            <torusGeometry args={[0.15,0.036,10,32]}/>
            <meshStandardMaterial color="#192536"/>
          </mesh>
          <mesh position={[0, 0, 0]}>
            <boxGeometry args={[0.65, 0.55, 0.48]} />
            <meshStandardMaterial color="#64748b" metalness={0.75} roughness={0.3} />
          </mesh>
          {/* Brass Nozzle Tip */}
          <mesh position={[0, -0.34, 0]}>
            <cylinderGeometry args={[0.09, 0.02, 0.22, 16]} />
            <meshStandardMaterial color="#eab308" metalness={0.44} roughness={0.1} />
          </mesh>

          {/* SENSOR 1: Nozzle Thermistor on Carriage */}
          <SensorMarker
            position={[0, -0.22, 0.26]}
            state={sensorMap['nozzle']?.state || 'ok'}
            name="Nozzle Thermistor"
            riskPct={sensorMap['nozzle']?.risk}
          />
        </group>

        {/* SENSOR 4: Vibration Sensor on Gantry End */}
        <SensorMarker
          position={[-1.65, 0.14, 0]}
          state={sensorMap['vibration']?.state || 'ok'}
          name="Vibration Sensor"
          riskPct={sensorMap['vibration']?.risk}
        />
      </group>

      {/* SENSOR 2: Bed Thermistor on Bed Corner */}
      <SensorMarker
        position={[-1.25, -0.78, 1.25]}
        state={sensorMap['bed']?.state || 'ok'}
        name="Bed Thermistor"
        riskPct={sensorMap['bed']?.risk}
      />

      {/* Printed Workpiece: 24 Layers Stack */}
      <group position={[0, -0.81, 0]}>
        {Array.from({ length: Math.min(layer, totalLayers) }).map((_, i) => {

          const y = i * layerHeight + layerHeight / 2;
          const shiftOffset = faultActive === "shift" && i === layer - 1 ? state.severity * 0.38 : 0;
          const isCurrent = i === layer - 1;

          return (
            <mesh key={i} position={[shiftOffset, y, 0]}>
              <boxGeometry args={[1.25, layerHeight * 0.95, 1.25]} />
              <meshStandardMaterial
                color={isCurrent ? '#62ebc0' : '#3979ff'}
                emissive={isCurrent ? '#62ebc0' : '#000000'}
                emissiveIntensity={isCurrent ? 0.3 : 0.0}
                roughness={0.35}
                metalness={0.3}
              />
            </mesh>
          );
        })}
      </group>
    </group>
  );
}

// 3D Twin Container with Preset Views
export default function Printer3D({ state }) {
  const [autoRotate, setAutoRotate] = useState(false);
  const [hasWebGL] = useState(() => !!document.createElement('canvas').getContext('webgl2'));
  const controlsRef = useRef();

  const setViewPreset = (x, y, z) => {
    if (controlsRef.current) {
      controlsRef.current.object.position.set(x, y, z);
      controlsRef.current.target.set(0, y === 0.8 ? -0.96 + state.layer * 2.04 / state.layer_total : 0.42, 0);
      controlsRef.current.update();
    }
  };

  if (!hasWebGL) {
    return (
      <div className="video">
        <p style={{ color: '#ffd692', fontWeight: 600 }}>WebGL is unavailable on this system.</p>
        <p style={{ fontSize: '0.85rem', color: '#d2ddeb' }}>Select Camera to view the chamber feed.</p>
      </div>
    );
  }

  return (
    <div className="stage" style={{ position: 'relative', padding: 0, overflow: 'hidden' }}>
      <Canvas dpr={[1, 1.5]} style={{ width: '100%', height: '100%', background: '#162235' }}>
        <PerspectiveCamera makeDefault position={[4.4, 3.8, 7.2]} fov={45} />
        <ambientLight intensity={1.6} />
        <directionalLight position={[6, 9, 6]} intensity={2.4} />
        <pointLight position={[-4, 4, -4]} intensity={0.6} />
        <pointLight position={[0, 4, 3]} color="#62ebc0" intensity={0.4} />

        <gridHelper args={[12, 24, '#1e293b', '#293951']} position={[0, -2.15, 0]} />

        <PrinterScene state={state} />

        <OrbitControls
          target={[0,0.42,0]} ref={controlsRef}
          enablePan={true}
          enableZoom={true}
          autoRotate={autoRotate}
          autoRotateSpeed={1.0}
          minDistance={2.5}
          maxDistance={12}
        />
      </Canvas>

      <div className="presets" role="group" aria-label="3D camera controls">
        <button onClick={() => setViewPreset(4.4,3.8,7.2)}><Crosshair/>Isometric</button>
        <button onClick={() => setViewPreset(0,7.5,0.1)}><Eye/>Top</button>
        <button onClick={() => setViewPreset(1.2,0.8,2.5)}><ZoomIn/>Carriage</button>
        <button aria-label="Rotate" aria-pressed={autoRotate} onClick={() => setAutoRotate(!autoRotate)}><RotateCw/></button>
        <button aria-label="Reset view" onClick={() => { setAutoRotate(false); setViewPreset(4.4,3.8,7.2); }}><RefreshCw/></button>
      </div>
    </div>
  );
}
