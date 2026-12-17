import { useEffect, useState } from 'react';

/** Mirrors the URL value into an editable draft and commits typing after 400 ms of inactivity. */
export function useDebouncedText(current: string, commit: (value: string) => void) {
  const [draft, setDraft] = useState(current);
  useEffect(() => setDraft(current), [current]);
  useEffect(() => {
    if (draft === current) return;
    const timer = setTimeout(() => commit(draft), 400);
    return () => clearTimeout(timer);
    // Only edits restart the timer, not renders that supply a new commit callback.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft]);
  return [draft, setDraft] as const;
}
