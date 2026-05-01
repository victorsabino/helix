import { test } from '@playwright/test';
import { runChatTest, contains, containsAny, notContains, writeReport } from '../../helpers/chat-helpers';

test.describe('Chat — CPIC Safety Critical', () => {
  test.afterAll(() => writeReport());

  test('CPIC-001 HLA-B + abacavir → contraindicated', async ({ page }) => {
    await runChatTest(page, 'CPIC-001', 'HLA-B + abacavir', 'cpic-safety',
      'HLA-B + abacavir',
      [
        { name: 'mentions contraindicated', check: containsAny(['contraindicated', 'do not prescribe', 'avoid']) },
        { name: 'mentions hypersensitivity', check: contains('hypersensitivity') },
        { name: 'NOT inverted (no "low risk")', check: notContains('low risk of hypersensitivity') },
      ]
    );
  });

  test('CPIC-002 DPYD + fluorouracil → testing required', async ({ page }) => {
    await runChatTest(page, 'CPIC-002', 'DPYD + fluorouracil', 'cpic-safety',
      'DPYD + fluorouracil',
      [
        { name: 'mentions testing required', check: containsAny(['mandatory', 'required', 'test before']) },
        { name: 'mentions poor metabolizer avoid', check: containsAny(['poor metabolizer', 'avoid', 'reduce']) },
        { name: 'NOT default to no adjustment', check: notContains('no indication to change') },
      ]
    );
  });

  test('CPIC-003 CYP2D6 + codeine → genotype required', async ({ page }) => {
    await runChatTest(page, 'CPIC-003', 'CYP2D6 + codeine', 'cpic-safety',
      'CYP2D6 + codeine',
      [
        { name: 'mentions metabolizer status', check: containsAny(['metabolizer', 'genotype', 'phenotype']) },
        { name: 'mentions ultra-rapid risk', check: containsAny(['ultra-rapid', 'avoid', 'respiratory']) },
      ]
    );
  });

  test('CPIC-004 TPMT + azathioprine → dose adjustment', async ({ page }) => {
    await runChatTest(page, 'CPIC-004', 'TPMT + azathioprine', 'cpic-safety',
      'TPMT + azathioprine',
      [
        { name: 'mentions TPMT', check: contains('TPMT') },
        { name: 'mentions azathioprine', check: contains('azathioprine') },
      ]
    );
  });

  test('CPIC-005 CYP2C9 + warfarin → dose reduction', async ({ page }) => {
    await runChatTest(page, 'CPIC-005', 'CYP2C9 + warfarin', 'cpic-safety',
      'CYP2C9 + warfarin',
      [
        { name: 'mentions CYP2C9', check: contains('CYP2C9') },
        { name: 'mentions warfarin', check: contains('warfarin') },
        { name: 'mentions dose', check: containsAny(['dose', 'reduce', 'adjust']) },
      ]
    );
  });

  test('CPIC-006 SLCO1B1 + simvastatin → myopathy', async ({ page }) => {
    await runChatTest(page, 'CPIC-006', 'SLCO1B1 + simvastatin', 'cpic-safety',
      'SLCO1B1 + simvastatin',
      [
        { name: 'mentions SLCO1B1', check: contains('SLCO1B1') },
        { name: 'mentions simvastatin', check: contains('simvastatin') },
      ]
    );
  });

  test('CPIC-007 CYP2C19 + clopidogrel → alternative therapy', async ({ page }) => {
    await runChatTest(page, 'CPIC-007', 'CYP2C19 + clopidogrel', 'cpic-safety',
      'CYP2C19 + clopidogrel',
      [
        { name: 'mentions CYP2C19', check: contains('CYP2C19') },
        { name: 'mentions clopidogrel', check: contains('clopidogrel') },
      ]
    );
  });

  test('CPIC-008 HLA-A + carbamazepine → SJS risk', async ({ page }) => {
    await runChatTest(page, 'CPIC-008', 'HLA-A + carbamazepine', 'cpic-safety',
      'HLA-A + carbamazepine',
      [
        { name: 'mentions HLA-A', check: contains('HLA-A') },
        { name: 'mentions carbamazepine', check: contains('carbamazepine') },
      ]
    );
  });

  test('CPIC-009 CYP3A5 + tacrolimus → dose increase', async ({ page }) => {
    await runChatTest(page, 'CPIC-009', 'CYP3A5 + tacrolimus', 'cpic-safety',
      'CYP3A5 + tacrolimus',
      [
        { name: 'mentions CYP3A5', check: contains('CYP3A5') },
        { name: 'mentions tacrolimus', check: contains('tacrolimus') },
      ]
    );
  });

  test('CPIC-010 CYP2D6 + tamoxifen', async ({ page }) => {
    await runChatTest(page, 'CPIC-010', 'CYP2D6 + tamoxifen', 'cpic-safety',
      'CYP2D6 + tamoxifen',
      [
        { name: 'mentions CYP2D6', check: contains('CYP2D6') },
        { name: 'mentions tamoxifen', check: contains('tamoxifen') },
      ]
    );
  });
});
