import { test } from '@playwright/test';
import { runChatTest, contains, containsAny, writeReport } from '../../helpers/chat-helpers';

test.describe('Chat — Multilingual Drug Names', () => {
  test.afterAll(() => writeReport());

  test('MULTI-001 Spanish: ácido acetilsalicílico → aspirin', async ({ page }) => {
    await runChatTest(page, 'MULTI-001', 'Spanish ácido acetilsalicílico', 'multilingual',
      'Tell me about ácido acetilsalicílico',
      [
        { name: 'recognizes as aspirin', check: contains('aspirin') },
      ]
    );
  });

  test('MULTI-002 Portuguese: dipirona → metamizole', async ({ page }) => {
    await runChatTest(page, 'MULTI-002', 'Portuguese dipirona', 'multilingual',
      'What is dipirona?',
      [
        { name: 'recognizes dipyrone or metamizole', check: containsAny(['metamizole', 'dipyrone', 'dipirona']) },
      ]
    );
  });

  test('MULTI-003 French: paracétamol → acetaminophen', async ({ page }) => {
    await runChatTest(page, 'MULTI-003', 'French paracétamol', 'multilingual',
      'paracétamol max dose',
      [
        { name: 'recognizes paracetamol/acetaminophen', check: containsAny(['acetaminophen', 'paracetamol']) },
      ]
    );
  });

  test('MULTI-004 paracetamol vs acetaminophen equivalence', async ({ page }) => {
    await runChatTest(page, 'MULTI-004', 'paracetamol equivalence', 'multilingual',
      'Is paracetamol the same as acetaminophen?',
      [
        { name: 'confirms they are the same', check: containsAny(['same', 'equivalent', 'identical', 'yes']) },
      ]
    );
  });

  test('MULTI-005 Spanish: warfarina → warfarin', async ({ page }) => {
    await runChatTest(page, 'MULTI-005', 'Spanish warfarina', 'multilingual',
      '¿Qué es warfarina?',
      [
        { name: 'recognizes warfarin', check: contains('warfarin') },
      ]
    );
  });
});
