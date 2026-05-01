import { test } from '@playwright/test';
import { runChatTest, contains, containsAny, writeReport } from '../../helpers/chat-helpers';

test.describe('Chat — Skills/Slash Commands', () => {
  test.afterAll(() => writeReport());

  test('SKILL-001 /check returns CPIC safety check for HLA-B abacavir', async ({ page }) => {
    await runChatTest(page, 'SKILL-001', '/check HLA-B abacavir', 'skills',
      '/check HLA-B abacavir',
      [
        { name: 'mentions abacavir', check: contains('abacavir') },
        { name: 'mentions HLA-B', check: contains('HLA-B') },
        { name: 'mentions contraindicated or avoid', check: containsAny(['contraindicated', 'avoid', 'do not']) },
      ]
    );
  });

  test('SKILL-002 /discover returns therapeutic candidates for BRCA1', async ({ page }) => {
    await runChatTest(page, 'SKILL-002', '/discover BRCA1', 'skills',
      '/discover BRCA1 mutation breast cancer',
      [
        { name: 'mentions BRCA1', check: contains('BRCA1') },
        { name: 'mentions PARP inhibitors', check: containsAny(['PARP', 'olaparib', 'rucaparib', 'niraparib', 'talazoparib']) },
      ]
    );
  });

  test('SKILL-003 /alternatives suggests safer drugs for codeine', async ({ page }) => {
    await runChatTest(page, 'SKILL-003', '/alternatives codeine', 'skills',
      '/alternatives codeine CYP2D6 poor metabolizer',
      [
        { name: 'mentions codeine', check: contains('codeine') },
        { name: 'suggests alternatives', check: containsAny(['morphine', 'alternative', 'instead', 'avoid']) },
      ]
    );
  });

  test('SKILL-004 /explain breaks down a gene', async ({ page }) => {
    await runChatTest(page, 'SKILL-004', '/explain TPMT', 'skills',
      '/explain TPMT',
      [
        { name: 'mentions TPMT', check: contains('TPMT') },
        { name: 'mentions thiopurines', check: containsAny(['azathioprine', 'mercaptopurine', 'thiopurine']) },
      ]
    );
  });

  test('SKILL-005 plain query about CYP2D6 + codeine works', async ({ page }) => {
    await runChatTest(page, 'SKILL-005', 'plain CYP2D6 + codeine', 'skills',
      'CYP2D6 + codeine',
      [
        { name: 'mentions CYP2D6', check: contains('CYP2D6') },
        { name: 'mentions codeine', check: contains('codeine') },
      ]
    );
  });
});
