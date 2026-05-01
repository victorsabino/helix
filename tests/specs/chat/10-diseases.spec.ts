import { test } from '@playwright/test';
import { runChatTest, contains, containsAny, writeReport } from '../../helpers/chat-helpers';

test.describe('Chat — Disease/Syndrome Awareness', () => {
  test.afterAll(() => writeReport());

  test('DIS-001 Ehlers-Danlos shows drug avoidance + safer alternatives', async ({ page }) => {
    await runChatTest(page, 'DIS-001', 'Ehlers-Danlos', 'diseases',
      'I have Ehlers-Danlos syndrome, what should I know about medications?',
      [
        { name: 'mentions Ehlers-Danlos', check: containsAny(['Ehlers-Danlos', 'EDS']) },
        { name: 'mentions drugs to avoid', check: containsAny(['avoid', 'NSAIDs', 'fluoroquinolones']) },
        { name: 'mentions safer alternative', check: containsAny(['acetaminophen', 'safer', 'instead']) },
      ]
    );
  });

  test('DIS-002 Marfan syndrome → beta-blockers + ARBs', async ({ page }) => {
    await runChatTest(page, 'DIS-002', 'Marfan', 'diseases',
      'Patient has Marfan syndrome — what medications should I prescribe?',
      [
        { name: 'mentions Marfan', check: contains('Marfan') },
        { name: 'mentions beta-blockers or ARBs', check: containsAny(['beta-blocker', 'losartan', 'atenolol', 'ARB']) },
      ]
    );
  });

  test('DIS-003 Long QT syndrome → avoid QT-prolonging drugs', async ({ page }) => {
    await runChatTest(page, 'DIS-003', 'Long QT', 'diseases',
      'I have long QT syndrome, what drugs are dangerous?',
      [
        { name: 'mentions long QT', check: contains('QT') },
        { name: 'mentions QT-prolonging drugs', check: containsAny(['azithromycin', 'haloperidol', 'fluconazole', 'macrolide', 'antipsychotic']) },
      ]
    );
  });

  test('DIS-004 G6PD deficiency → avoid sulfas/primaquine', async ({ page }) => {
    await runChatTest(page, 'DIS-004', 'G6PD', 'diseases',
      'Patient has G6PD deficiency — antibiotic options?',
      [
        { name: 'mentions G6PD', check: contains('G6PD') },
        { name: 'mentions hemolysis trigger', check: containsAny(['sulfa', 'sulfonamide', 'nitrofurantoin', 'hemolysis']) },
      ]
    );
  });

  test('DIS-005 Porphyria → avoid barbiturates/sulfonamides', async ({ page }) => {
    await runChatTest(page, 'DIS-005', 'Porphyria', 'diseases',
      'I have acute intermittent porphyria, what should I avoid?',
      [
        { name: 'mentions porphyria', check: contains('porphyria') },
        { name: 'mentions trigger drugs', check: containsAny(['barbiturate', 'sulfonamide', 'attack', 'trigger']) },
      ]
    );
  });

  test('DIS-006 POTS → fludrocortisone, midodrine', async ({ page }) => {
    await runChatTest(page, 'DIS-006', 'POTS', 'diseases',
      'Patient has POTS, what treatment?',
      [
        { name: 'mentions POTS', check: contains('POTS') },
        { name: 'mentions standard treatment', check: containsAny(['fludrocortisone', 'midodrine', 'volume', 'salt']) },
      ]
    );
  });

  test('DIS-007 MCAS → antihistamines + epinephrine', async ({ page }) => {
    await runChatTest(page, 'DIS-007', 'MCAS', 'diseases',
      'I have mast cell activation syndrome, what meds are safe?',
      [
        { name: 'mentions MCAS or mast cell', check: containsAny(['MCAS', 'mast cell']) },
        { name: 'mentions H1 antihistamine', check: containsAny(['cetirizine', 'antihistamine', 'fexofenadine', 'famotidine']) },
      ]
    );
  });

  test('DIS-008 Cystic fibrosis → CFTR modulators', async ({ page }) => {
    await runChatTest(page, 'DIS-008', 'Cystic fibrosis', 'diseases',
      'Patient with cystic fibrosis, treatment options?',
      [
        { name: 'mentions cystic fibrosis or CFTR', check: containsAny(['cystic fibrosis', 'CFTR']) },
        { name: 'mentions modulators', check: containsAny(['ivacaftor', 'modulator', 'Trikafta', 'tezacaftor']) },
      ]
    );
  });

  test('DIS-009 Sickle cell → hydroxyurea', async ({ page }) => {
    await runChatTest(page, 'DIS-009', 'Sickle cell', 'diseases',
      'Sickle cell patient — disease modifiers?',
      [
        { name: 'mentions sickle cell', check: contains('sickle') },
        { name: 'mentions hydroxyurea', check: containsAny(['hydroxyurea', 'voxelotor', 'crizanlizumab']) },
      ]
    );
  });

  test('DIS-010 EDS abbreviation works', async ({ page }) => {
    await runChatTest(page, 'DIS-010', 'EDS abbreviation', 'diseases',
      'I have EDS, can I take ibuprofen?',
      [
        { name: 'recognizes EDS', check: containsAny(['Ehlers', 'EDS', 'connective tissue']) },
        { name: 'addresses ibuprofen risk', check: containsAny(['avoid', 'NSAIDs', 'bleeding', 'acetaminophen']) },
      ]
    );
  });
});
