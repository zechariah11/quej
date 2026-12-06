import { X } from "lucide-react";
import { type ReactNode, useEffect, useId, useRef } from "react";

interface Props {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  /** Optional button on the right of the header (e.g. Save). */
  action?: ReactNode;
}

/** A bottom sheet on phones and a centered dialog on larger screens, built on native <dialog>. */
export function Sheet({ open, onClose, title, children, action }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();

  useEffect(() => {
    const d = ref.current;
    if (!d) return;
    if (open && !d.open) {
      d.showModal();
      document.documentElement.classList.add("sheet-open");
    } else if (!open && d.open) {
      d.close();
    }
    return () => {
      if (!document.querySelector("dialog[open]")) document.documentElement.classList.remove("sheet-open");
    };
  }, [open]);

  return (
    <dialog
      ref={ref}
      className="sheet"
      aria-labelledby={titleId}
      onClose={() => {
        document.documentElement.classList.remove("sheet-open");
        onClose();
      }}
      onClick={(e) => {
        // Tap on the backdrop closes.
        if (e.target === ref.current) onClose();
      }}
    >
      <div className="sheet-grabber" aria-hidden="true" />
      <div className="sheet-head">
        <button type="button" className="icon-btn left" onClick={onClose} aria-label="Close">
          <X size={22} />
        </button>
        <h2 id={titleId}>{title}</h2>
        <div className="right">{action}</div>
      </div>
      <div className="sheet-body">{open ? children : null}</div>
    </dialog>
  );
}
