export const SOP = {
  error: {
    cause: 'The digital twin could not complete a monitoring update. The print is paused until the monitoring issue has been checked.',
    steps: [
      { action: 'Check the backend console', detail: 'Review the reported error and correct the failed service or configuration.' },
      { action: 'Verify printer and sensor connections', detail: 'Confirm telemetry and camera connections are stable before continuing.' },
      { action: 'Confirm monitoring is healthy', detail: 'Check the backend health endpoint and verify the twin is receiving fresh telemetry.' },
      { action: 'Restart only after correcting the cause', detail: 'Once monitoring is healthy, restart the job to begin with a clean state.' },
    ]
  },
  under: {
    cause: 'Insufficient filament is reaching the nozzle. Likely causes: partial clog, low temp, or filament grinding.',
    steps: [
      { action: 'Raise nozzle temperature', detail: 'Increase by 5–10 °C from current setting to improve melt-flow.' },
      { action: 'Inspect filament path', detail: 'Check for tangles at spool, sharp bends, or grinding debris at extruder.' },
      { action: 'Cold-pull nozzle', detail: 'Heat to 200 °C, push filament through, cool to 90 °C, pull cleanly to dislodge partial clog.' },
      { action: 'Reduce print speed', detail: 'Lower speed by 15–20% to give extruder more time per mm.' },
      { action: 'Verify flow with test cube', detail: 'Print a single-wall cylinder at reduced speed and check for consistent bead width.' },
    ]
  },
  warp: {
    cause: 'Part is lifting or curling at corners due to thermal contraction. Continued printing will worsen the deformation.',
    steps: [
      { action: 'Raise bed temperature', detail: 'Increase by 5–10 °C. For PLA stay ≤ 65 °C, ABS ≤ 110 °C.' },
      { action: 'Clean bed surface', detail: 'Wipe with IPA 91%+ on a microfibre cloth. Oils from skin prevent adhesion.' },
      { action: 'Close enclosure doors', detail: 'Cold drafts create temperature gradients that cause warping. Seal all vents.' },
      { action: 'Apply bed adhesive', detail: 'Glue stick (PVA), hairspray, or specialized 3D adhesive on the build plate.' },
      { action: 'Add brim in slicer', detail: 'Re-slice with a 5–8 mm brim to increase first-layer contact area for next attempt.' },
    ]
  },
  shift: {
    cause: 'The print head skipped position on X or Y axis. Likely belt slip, motor driver overload, or collision with print.',
    steps: [
      { action: 'Check belt tension', detail: 'Pluck each belt — it should twang like a guitar string. Tighten if loose.' },
      { action: 'Inspect stepper drivers', detail: 'Touch driver heatsinks carefully — hot to touch is normal, burning-hot is overload.' },
      { action: 'Lower acceleration settings', detail: 'Reduce X/Y acceleration 20–30% in firmware or slicer. High jerk causes skipped steps.' },
      { action: 'Clear print debris', detail: 'Any blob or stringing on the part can cause future collisions — remove before resuming.' },
      { action: 'Tighten pulleys', detail: 'Check all GT2 pulleys on motor shafts for set-screw tightness.' },
    ]
  },
  string: {
    cause: 'Excess filament drools from nozzle during travel moves, creating thin strings between features.',
    steps: [
      { action: 'Lower nozzle temperature', detail: 'Reduce 5–10 °C. At lower temps filament is less runny and ooze is reduced.' },
      { action: 'Increase retraction distance', detail: 'Add 0.5–1 mm retraction. For Bowden setups try 4–6 mm, direct-drive 1–2 mm.' },
      { action: 'Increase travel speed', detail: 'Faster travel means less time for ooze. Set to 150–200 mm/s if printer supports it.' },
      { action: 'Enable part cooling fan', detail: 'Strong cooling solidifies the filament faster, reducing ooze.' },
      { action: 'Enable coasting / wipe', detail: 'Slicer coasting stops extrusion just before the end of a segment, using internal pressure instead.' },
    ]
  },
  spag: {
    cause: 'Part has detached from the bed or collapsed. Filament is being extruded into empty air, forming tangled strands.',
    steps: [
      { action: 'Do NOT resume print', detail: 'The part has failed. Resuming will jam the hotend with a filament blob.' },
      { action: 'Clear the bed safely', detail: 'After cooling, carefully remove spaghetti with gloves. Avoid scratching build plate.' },
      { action: 'Heat nozzle to clear blob', detail: 'If filament is stuck on nozzle, heat to 230 °C and gently remove with tweezers.' },
      { action: 'Re-check first layer calibration', detail: 'Run bed leveling again. A too-high first layer is the primary cause of spaghetti.' },
      { action: 'Restart job with improvements', detail: 'Add brim, reduce initial layer speed 50%, ensure platform is clean and warm.' },
    ]
  }
};