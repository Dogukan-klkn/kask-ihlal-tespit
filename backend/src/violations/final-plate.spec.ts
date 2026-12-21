import { BadRequestException } from '@nestjs/common';
import { describe, expect, it } from 'vitest';
import { finalPlate } from './violations.service.js';

const read = { plateText: '34ABC123', plateStatus: 'READ' };
const unreadable = { plateText: null, plateStatus: 'UNREADABLE' };

describe('finalPlate (decisions 74, 79)', () => {
  it('confirming a READ suggestion as it is gives OCR_ACCEPTED', () => {
    expect(finalPlate({ decision: 'CONFIRMED' }, read)).toEqual({ confirmedPlate: '34ABC123', plateSource: 'OCR_ACCEPTED' });
    expect(finalPlate({ decision: 'CONFIRMED', plateText: '34ABC123' }, read)).toEqual({ confirmedPlate: '34ABC123', plateSource: 'OCR_ACCEPTED' });
  });

  it('a different plate on a READ suggestion is OFFICER_CORRECTED', () => {
    expect(finalPlate({ decision: 'CONFIRMED', plateText: '34ABC124' }, read)).toEqual({ confirmedPlate: '34ABC124', plateSource: 'OFFICER_CORRECTED' });
  });

  it('without a suggestion the officer must enter the plate (OFFICER_ENTERED)', () => {
    expect(() => finalPlate({ decision: 'CONFIRMED' }, unreadable)).toThrow(BadRequestException);
    expect(finalPlate({ decision: 'CONFIRMED', plateText: '06YZ4321' }, unreadable)).toEqual({ confirmedPlate: '06YZ4321', plateSource: 'OFFICER_ENTERED' });
  });

  it('a text left on a non-READ row is not treated as a suggestion', () => {
    expect(() => finalPlate({ decision: 'CONFIRMED' }, { plateText: '34ABC123', plateStatus: 'UNREADABLE' })).toThrow(BadRequestException);
  });

  it('rejects plates outside the Turkish format', () => {
    expect(() => finalPlate({ decision: 'CONFIRMED', plateText: '34AQ123' }, read)).toThrow(/not a valid/);
  });

  it('REJECTED and PLATE_UNIDENTIFIED carry no plate', () => {
    for (const decision of ['REJECTED', 'PLATE_UNIDENTIFIED'] as const) {
      expect(finalPlate({ decision }, read)).toEqual({ confirmedPlate: null, plateSource: null });
      expect(() => finalPlate({ decision, plateText: '34ABC123' }, read)).toThrow(BadRequestException);
    }
  });
});

describe('finalPlate on a camera with Indian plates (decision 96)', () => {
  const ocr = { plateText: 'TS17C3932', plateStatus: 'READ' };
  it('accepts, corrects and enters Indian plates', () => {
    expect(finalPlate({ decision: 'CONFIRMED' }, ocr, 'IN')).toEqual({ confirmedPlate: 'TS17C3932', plateSource: 'OCR_ACCEPTED' });
    expect(finalPlate({ decision: 'CONFIRMED', plateText: 'TS17C3933' }, ocr, 'IN').plateSource).toBe('OFFICER_CORRECTED');
    expect(finalPlate({ decision: 'CONFIRMED', plateText: 'TS15EG8120' }, unreadable, 'IN').plateSource).toBe('OFFICER_ENTERED');
  });
  it('checks the plate against the country of the camera', () => {
    expect(() => finalPlate({ decision: 'CONFIRMED', plateText: '34ABC123' }, unreadable, 'IN')).toThrow(/not a valid Indian plate/);
    expect(() => finalPlate({ decision: 'CONFIRMED', plateText: 'TS17C3932' }, unreadable)).toThrow(/not a valid Turkish plate/);
  });
});
