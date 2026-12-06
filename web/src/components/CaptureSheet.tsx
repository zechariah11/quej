import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ClipboardPaste, ImagePlus, Share, X } from "lucide-react";
import { type ClipboardEvent, type DragEvent, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api";
import { keys } from "../hooks";
import { Sheet } from "./Sheet";
import { useToast } from "./Toast";

const MAX_IMAGES = 10;
const MAX_MB = 12;

interface Picked {
  file: File;
  url: string;
}

interface Props {
  open: boolean;
  onClose: () => void;
  initialText?: string;
}

export function CaptureSheet({ open, onClose, initialText = "" }: Props) {
  const [text, setText] = useState(initialText);
  const [files, setFiles] = useState<Picked[]>([]);
  const [error, setError] = useState<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();
  const toast = useToast();
  const navigate = useNavigate();
  const canPaste = typeof navigator !== "undefined" && Boolean(navigator.clipboard?.readText);

  useEffect(() => {
    if (open) setText(initialText);
  }, [open, initialText]);

  // Free the preview URLs when the sheet closes.
  useEffect(() => {
    if (!open) {
      setFiles((fs) => {
        fs.forEach((f) => URL.revokeObjectURL(f.url));
        return [];
      });
      setError(null);
    }
  }, [open]);

  const save = useMutation({
    mutationFn: async () => {
      const form = new FormData();
      if (text.trim()) form.append("text", text.trim());
      files.forEach((f, i) => form.append("file", f.file, f.file.name || `image-${i + 1}.jpg`));
      return api.post<{ id: string; message: string }>("/api/captures", form);
    },
    onSuccess: (res) => {
      toast(res.message);
      setText("");
      void qc.invalidateQueries({ queryKey: keys.crate });
      onClose();
      navigate("/");
    },
    onError: (e: Error) => setError(e.message),
  });

  function addFiles(list: FileList | File[]) {
    setError(null);
    const incoming = Array.from(list).filter((f) => f.type.startsWith("image/") || /\.(heic|heif)$/i.test(f.name));
    const tooBig = incoming.find((f) => f.size > MAX_MB * 1024 * 1024);
    if (tooBig) {
      setError(`Each image must be under ${MAX_MB} MB.`);
      return;
    }
    setFiles((cur) => {
      const room = MAX_IMAGES - cur.length;
      if (incoming.length > room) setError(`Up to ${MAX_IMAGES} images per save.`);
      return [...cur, ...incoming.slice(0, Math.max(0, room)).map((file) => ({ file, url: URL.createObjectURL(file) }))];
    });
  }

  async function pasteFromClipboard() {
    try {
      const t = await navigator.clipboard.readText();
      if (t) setText((cur) => (cur ? `${cur}\n${t}` : t));
    } catch {
      setError("Couldn't read the clipboard. Long-press the box and choose Paste instead.");
    }
  }

  function onPaste(e: ClipboardEvent) {
    if (e.clipboardData.files.length) {
      e.preventDefault();
      addFiles(e.clipboardData.files);
    }
  }

  function onDrop(e: DragEvent) {
    if (e.dataTransfer.files.length) {
      e.preventDefault();
      addFiles(e.dataTransfer.files);
    }
  }

  const empty = !text.trim() && files.length === 0;

  return (
    <Sheet
      open={open}
      onClose={onClose}
      title="Save to crate"
      action={
        <button
          type="submit"
          form="capture-form"
          className="btn btn-primary btn-sm"
          disabled={empty || save.isPending}
        >
          {save.isPending ? "Saving…" : "Save"}
        </button>
      }
    >
      <form
        id="capture-form"
        onSubmit={(e) => {
          e.preventDefault();
          if (!empty) save.mutate();
        }}
        onDragOver={(e) => e.preventDefault()}
        onDrop={onDrop}
      >
        {error ? (
          <p className="error" role="alert">
            {error}
          </p>
        ) : null}
        <label className="field">
          <span>Caption, link or note</span>
          <textarea
            className="textarea"
            value={text}
            onChange={(e) => setText(e.target.value)}
            onPaste={onPaste}
            placeholder={"Paste an Instagram caption or link…\ne.g. 12.01 – 12.20 성수 팝업, 11:00–20:00"}
            maxLength={20000}
            autoCapitalize="sentences"
          />
        </label>
        <div className="paste-row">
          {canPaste ? (
            <button type="button" className="btn btn-quiet" onClick={pasteFromClipboard}>
              <ClipboardPaste size={18} aria-hidden="true" /> Paste
            </button>
          ) : null}
          <button type="button" className="btn btn-quiet" onClick={() => input.current?.click()}>
            <ImagePlus size={18} aria-hidden="true" /> Screenshots
          </button>
          <input
            ref={input}
            type="file"
            accept="image/*,.heic,.heif"
            multiple
            hidden
            onChange={(e) => {
              if (e.target.files) addFiles(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
        {files.length ? (
          <div className="previews">
            {files.map((f, i) => (
              <div className="preview" key={f.url}>
                <img src={f.url} alt={`Screenshot ${i + 1}`} />
                <button
                  type="button"
                  aria-label={`Remove screenshot ${i + 1}`}
                  onClick={() => {
                    URL.revokeObjectURL(f.url);
                    setFiles((cur) => cur.filter((x) => x.url !== f.url));
                  }}
                >
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
            ))}
          </div>
        ) : null}
        <p className="hint">
          We read the dates, hours and place for you. Screenshots of a post's dates and venue work best.
        </p>
        <div className="tip">
          <Share size={18} aria-hidden="true" />
          <span>
            Faster on iPhone: share straight from Instagram with the quej Shortcut.{" "}
            <Link to="/settings#shortcut" onClick={onClose}>
              Set it up
            </Link>
          </span>
        </div>
      </form>
    </Sheet>
  );
}
