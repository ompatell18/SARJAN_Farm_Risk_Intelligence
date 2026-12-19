import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { createEmptyIndicators, toAgriculturalIndicators, validateIndicators } from '../../../lib/indicators';
import { AgriculturalIndicatorForm } from '../AgriculturalIndicatorForm';

function Harness({ initialMode = 'REAL_SUPPLIED' as const, touched = true }) {
  const [state, setState] = useState(() => createEmptyIndicators(initialMode));
  const validation = validateIndicators(state);
  return <AgriculturalIndicatorForm value={state} onChange={setState} validation={validation} touched={touched} />;
}

describe('AgriculturalIndicatorForm', () => {
  it('shows missing-data status and distinguishes user-supplied vs external observations', () => {
    render(<Harness />);
    expect(screen.getByText(/0\/4 groups user-supplied/i)).toBeInTheDocument();
    expect(screen.getByText(/Verified external observations: None configured/i)).toBeInTheDocument();
    expect(screen.getByText(/Missing: Vegetation \/ NDVI, Weather & Drought, Irrigation & Water, Market & Road Access/i)).toBeInTheDocument();
  });

  it('switches to synthetic demonstration mode and hides supplied inputs', () => {
    render(<Harness />);
    const modeSelect = screen.getByLabelText(/^Data mode$/i);
    fireEvent.change(modeSelect, { target: { value: 'SYNTHETIC_DEMONSTRATION' } });
    expect(screen.getByText(/Synthetic demonstration mode selected/i)).toBeInTheDocument();
    expect(screen.queryByText(/A\. Vegetation & Crop Observations/i)).not.toBeInTheDocument();
  });

  it('validates invalid dates, NDVI bounds, and irrigation consistency', () => {
    const state = createEmptyIndicators('REAL_SUPPLIED');
    state.observationDate = '15-11-2023';
    state.vegetation[0]!.ndviMin = '0.8';
    state.vegetation[0]!.ndviMean = '0.4';
    state.vegetation[0]!.ndviMax = '0.7';
    state.irrigationType = 'NONE';
    state.irrigationAvailable = true;

    const v = validateIndicators(state);
    expect(v.errors.observationDate).toMatch(/YYYY-MM-DD/i);
    expect(v.errors['veg.KHARIF_2021.ndviMean']).toMatch(/ndvi_min <= ndvi_mean <= ndvi_max/i);
    expect(v.errors.irrigationType).toMatch(/NONE/i);
  });

  it('builds complete AgriculturalIndicatorsRequest when all 4 groups are filled', () => {
    const state = createEmptyIndicators('REAL_SUPPLIED');
    state.observationDate = '2023-11-15';
    for (const row of state.vegetation) {
      row.ndviMin = '0.2';
      row.ndviMean = '0.5';
      row.ndviMax = '0.75';
      row.ndviStd = '0.1';
      row.cropType = 'WHEAT';
    }
    for (const row of state.weather) {
      row.rainfallMm = '600';
      row.rainfallNormalMm = '650';
      row.tmaxMeanC = '32';
      row.tmaxAnomalyC = '0.5';
      row.heatStressDays = '10';
      row.droughtIndex = '0.4';
    }
    state.irrigationAvailable = true;
    state.irrigationType = 'CANAL';
    state.irrigationReliability = '0.8';
    state.irrigatedAreaFraction = '0.9';
    state.distanceToMarketKm = '8.5';
    state.distanceToPavedRoadKm = '2.0';
    state.roadType = 'PAVED_ALL_WEATHER';

    const v = validateIndicators(state);
    expect(Object.keys(v.errors)).toHaveLength(0);
    expect(v.availableGroups).toHaveLength(4);
    expect(v.missingGroups).toHaveLength(0);

    const req = toAgriculturalIndicators(state);
    expect(req?.schemaVersion).toBe('1.0');
    expect(req?.vegetation?.ndviSeasons).toHaveLength(5);
    expect(req?.weather?.weatherSeasons).toHaveLength(5);
    expect(req?.irrigation?.irrigationType).toBe('CANAL');
    expect(req?.market?.distanceToMarketMethod).toBe('road_network');
  });

  it('starts collapsed when collapsible and defaultOpen=false and opens on toggle click', () => {
    function CollapsibleHarness() {
      const [state, setState] = useState(() => createEmptyIndicators('REAL_SUPPLIED'));
      const validation = validateIndicators(state);
      return (
        <AgriculturalIndicatorForm
          value={state}
          onChange={setState}
          validation={validation}
          collapsible
          defaultOpen={false}
        />
      );
    }

    render(<CollapsibleHarness />);
    expect(screen.queryByLabelText(/^Data mode$/i)).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Expand agricultural indicators/i }));
    expect(screen.getByLabelText(/^Data mode$/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Collapse agricultural indicators/i }));
    expect(screen.queryByLabelText(/^Data mode$/i)).not.toBeInTheDocument();
  });
});
