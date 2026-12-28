import { useEffect, useRef, useState } from "react";
import type { DemandPage } from "./demandApi";
import "./deleteDemand.css";

export type Row = DemandPage["items"][number];

type Props = {
  row: Row;
  onCancel: () => void;
  onRefresh: (message: string) => void;
  onExpired: () => void;
};

export default function DeleteDemand({
  row,
  onCancel,
  onRefresh,
  onExpired,
}: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const sending = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const element = dialog.current!;
    element.showModal();
    return () => element.close();
  }, []);

  async function confirm() {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    setError("");
    try {
      const response = await fetch("/api/demandas/" + row.id, {
        method: "DELETE",
        signal: AbortSignal.timeout(15000),
      });
      switch (response.status) {
        case 204:
          return onRefresh("Demanda excluída.");
        case 404:
          return onRefresh("A demanda já não está disponível.");
        case 401:
          return onExpired();
        case 403:
          return setError("Você não tem permissão para excluir esta demanda.");
        case 409:
          return setError(
            "Conflito ao excluir. Confira a demanda e tente novamente.",
          );
        default:
          throw new Error();
      }
    } catch {
      setError(
        "Não foi possível confirmar a exclusão. Confira a lista antes de tentar novamente.",
      );
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  return (
    <dialog
      className="remove-dialog"
      ref={dialog}
      aria-labelledby="remove-title"
      aria-describedby="remove-info"
      onCancel={(event) => {
        event.preventDefault();
        if (!sending.current) onCancel();
      }}
    >
      <h2 id="remove-title">Excluir demanda?</h2>
      <div id="remove-info">
        <strong>
          {row.project_name} · ID {row.id}
        </strong>
        <p>
          {row.area_name ?? "Área não informada"} · {row.status}
        </p>
        <p>Esta ação não pode ser desfeita.</p>
        {row.source_item !== null && (
          <p>
            Se o item {row.source_item} continuar na planilha, a próxima
            importação poderá recriá-lo.
          </p>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="row-actions">
        <button className="secondary" disabled={busy} onClick={onCancel}>
          Cancelar
        </button>
        <button className="danger" disabled={busy} onClick={confirm}>
          {busy ? "Excluindo…" : "Confirmar exclusão"}
        </button>
      </div>
    </dialog>
  );
}
