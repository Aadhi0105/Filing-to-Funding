"use client";

import { useActionState, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "../../components/ui/button";
import type { components } from "../api-types";
import { removeFunding, saveFunding } from "./funding-actions";

function useSavedDestination(destination?: string) {
  const router = useRouter();
  useEffect(() => {
    if (destination) router.push(destination);
  }, [destination, router]);
}

export function SaveFundingForm({ inputs, dataset }: { inputs: components["schemas"]["ScenarioInputs"]; dataset: string }) {
  const [name, setName] = useState("");
  const [state, action, pending] = useActionState(saveFunding, {});
  useSavedDestination(state.destination);
  return <form className="research-body analyst-funding-save" action={action}>
    <input type="hidden" name="inputs" value={JSON.stringify(inputs)} />
    <input type="hidden" name="dataset" value={dataset} />
    <div className="field"><label htmlFor="saved-scenario-name">Scenario name</label>
      <input id="saved-scenario-name" name="name" maxLength={80} value={name}
        onChange={(event) => setName(event.currentTarget.value)} required />
    </div>
    <Button type="submit" variant="primary" disabled={pending}>{pending ? "Saving…" : "Save scenario"}</Button>
    {state.error && <p className="analyst-error" role="alert">{state.error}</p>}
  </form>;
}

export function RemoveFundingForm({ id }: { id: string }) {
  const [confirm, setConfirm] = useState(false);
  const [state, action, pending] = useActionState(removeFunding, {});
  useSavedDestination(state.destination);
  return <form action={action} className="analyst-remove">
    <input type="hidden" name="id" value={id} />
    {confirm ? <>
      <Button type="submit" disabled={pending}>Confirm removal</Button>
      <Button type="button" onClick={() => setConfirm(false)}>Cancel</Button>
    </> : <Button type="button" onClick={() => setConfirm(true)}>Remove this scenario</Button>}
    {state.error && <p role="alert">{state.error}</p>}
  </form>;
}
