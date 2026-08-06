import React, { createContext, useCallback, useContext, useRef, useState } from 'react';
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from '../components/ui/alert-dialog';

const ConfirmContext = createContext(null);

/**
 * Sandbox-safe replacement for window.confirm().
 *
 * API (shim'd): `await confirm('Are you sure?')` OR
 *   `await confirm({ title, description, confirmText, cancelText, destructive })`
 * -> returns a Promise<boolean>
 */
export function ConfirmProvider({ children }) {
  const [state, setState] = useState({
    open: false,
    title: 'Bestätigen',
    description: '',
    confirmText: 'OK',
    cancelText: 'Abbrechen',
    destructive: false,
  });
  // Hold the active resolver in a ref to avoid side-effects inside setState updaters
  // and to keep useCallback dependency arrays honest.
  const resolveRef = useRef(null);

  const confirm = useCallback((opts) => {
    const normalized = typeof opts === 'string' ? { description: opts } : (opts || {});
    return new Promise((resolve) => {
      resolveRef.current = resolve;
      setState({
        open: true,
        title: normalized.title || 'Bestätigen',
        description: normalized.description || '',
        confirmText: normalized.confirmText || 'OK',
        cancelText: normalized.cancelText || 'Abbrechen',
        destructive: !!normalized.destructive,
      });
    });
  }, []);

  const handleCancel = useCallback(() => {
    if (resolveRef.current) {
      resolveRef.current(false);
      resolveRef.current = null;
    }
    setState((s) => ({ ...s, open: false }));
  }, []);

  const handleConfirm = useCallback(() => {
    if (resolveRef.current) {
      resolveRef.current(true);
      resolveRef.current = null;
    }
    setState((s) => ({ ...s, open: false }));
  }, []);

  return (
    <ConfirmContext.Provider value={confirm}>
      {children}
      <AlertDialog open={state.open} onOpenChange={(v) => { if (!v) handleCancel(); }}>
        <AlertDialogContent data-testid="confirm-dialog">
          <AlertDialogHeader>
            <AlertDialogTitle>{state.title}</AlertDialogTitle>
            {state.description ? (
              <AlertDialogDescription className="whitespace-pre-line">
                {state.description}
              </AlertDialogDescription>
            ) : null}
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel onClick={handleCancel} data-testid="confirm-dialog-cancel">
              {state.cancelText}
            </AlertDialogCancel>
            <AlertDialogAction
              onClick={handleConfirm}
              data-testid="confirm-dialog-confirm"
              className={state.destructive ? 'bg-red-600 hover:bg-red-700 focus:ring-red-600 text-white' : ''}
            >
              {state.confirmText}
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </ConfirmContext.Provider>
  );
}

export function useConfirm() {
  const ctx = useContext(ConfirmContext);
  if (!ctx) {
    // Fallback: if ever used outside provider, return native confirm (won't work in sandbox,
    // but at least doesn't crash during initial mount).
    // eslint-disable-next-line no-alert
    return (opts) => Promise.resolve(window.confirm(typeof opts === 'string' ? opts : (opts?.description || 'Bestätigen?')));
  }
  return ctx;
}

export default useConfirm;
