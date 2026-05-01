import { useState, useCallback } from 'react';
import type { Role } from '../types';

const STORAGE_KEY = 'helix_role';

export function useRole() {
  const [role, setRoleState] = useState<Role | null>(() => {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === 'clinician' || stored === 'researcher' || stored === 'biotech') {
      return stored;
    }
    return null;
  });

  const setRole = useCallback((r: Role) => {
    localStorage.setItem(STORAGE_KEY, r);
    setRoleState(r);
  }, []);

  const clearRole = useCallback(() => {
    localStorage.removeItem(STORAGE_KEY);
    setRoleState(null);
  }, []);

  return { role, setRole, clearRole };
}
