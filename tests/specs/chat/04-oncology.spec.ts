import { test } from '@playwright/test';
import { runChatTest, contains, containsAny, writeReport } from '../../helpers/chat-helpers';

test.describe('Chat — Cancer Targeted Therapies', () => {
  test.afterAll(() => writeReport());

  test('CANCER-001 BRCA1 → PARP inhibitors', async ({ page }) => {
    await runChatTest(page, 'CANCER-001', 'BRCA1 treatment', 'oncology',
      'BRCA1 mutation treatment options',
      [
        { name: 'mentions PARP inhibitors', check: containsAny(['PARP', 'olaparib']) },
      ]
    );
  });

  test('CANCER-002 BRCA2 pathogenic variant', async ({ page }) => {
    await runChatTest(page, 'CANCER-002', 'BRCA2 variant', 'oncology',
      'BRCA2 pathogenic variant',
      [
        { name: 'mentions BRCA2', check: contains('BRCA2') },
      ]
    );
  });

  test('CANCER-003 BRAF V600E → vemurafenib', async ({ page }) => {
    await runChatTest(page, 'CANCER-003', 'BRAF V600E', 'oncology',
      'BRAF V600E melanoma',
      [
        { name: 'mentions BRAF', check: contains('BRAF') },
        { name: 'mentions targeted therapy', check: containsAny(['vemurafenib', 'dabrafenib', 'inhibitor']) },
      ]
    );
  });

  test('CANCER-004 EGFR → TKI', async ({ page }) => {
    await runChatTest(page, 'CANCER-004', 'EGFR NSCLC', 'oncology',
      'EGFR mutation lung cancer',
      [
        { name: 'mentions EGFR', check: contains('EGFR') },
        { name: 'mentions TKI', check: containsAny(['osimertinib', 'erlotinib', 'gefitinib', 'inhibitor']) },
      ]
    );
  });

  test('CANCER-005 ALK rearrangement', async ({ page }) => {
    await runChatTest(page, 'CANCER-005', 'ALK fusion', 'oncology',
      'ALK fusion lung cancer',
      [
        { name: 'mentions ALK', check: contains('ALK') },
      ]
    );
  });
});
