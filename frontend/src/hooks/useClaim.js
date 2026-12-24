import { useCallback, useEffect, useState } from "react";
import { getClaim } from "../api/client.js";

/** Loads a claim and keeps polling while the agent is working or the email is still being sent. */
export function useClaim(claimId) {
  const [claim, setClaim] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      setClaim(await getClaim(claimId));
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [claimId]);

  useEffect(() => {
    setLoading(true);
    setClaim(null);
    load();
  }, [load]);

  const busy = claim?.status === "processing" || claim?.email_status === "pending";
  useEffect(() => {
    if (!busy) return undefined;
    const timer = setInterval(load, 2000);
    return () => clearInterval(timer);
  }, [busy, load]);

  return { claim, setClaim, error, loading, reload: load };
}
