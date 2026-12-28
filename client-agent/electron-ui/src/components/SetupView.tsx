import { useState } from "react";
import { Radio, Server } from "lucide-react";
import {
  GlassActionButton,
  GlassButton,
  GlassCard,
} from "@/components/liquid-glass";
import { GlassInput } from "@/components/liquid-glass/glass-input";
import { GlassSelect } from "@/components/liquid-glass/glass-select";
import { Switch } from "@/components/liquid-glass/controls/Switch";

const PC_OPTIONS = Array.from({ length: 8 }, (_, i) => {
  const id = `PC-${String(i + 1).padStart(2, "0")}`;
  return { value: id, label: id };
});

interface SetupViewProps {
  initialPc: string;
  initialServer: string;
  onDiscover: (pcId: string) => Promise<string[]>;
  onConnect: (pcId: string, server: string, secret: string, allowInsecure: boolean) => Promise<void>;
  onDemo: (pcId: string) => void;
}

export function SetupView({
  initialPc,
  initialServer,
  onDiscover,
  onConnect,
  onDemo,
}: SetupViewProps) {
  const [pcId, setPcId] = useState(initialPc || "PC-01");
  const [server, setServer] = useState(initialServer || "");
  const [secret, setSecret] = useState("");
  const [allowInsecure, setAllowInsecure] = useState(false);
  const [servers, setServers] = useState<string[]>([]);
  const [feedback, setFeedback] = useState("");

  const handleScan = async () => {
    setFeedback("Yerel ağda sunucu aranıyor…");
    const found = await onDiscover(pcId);
    setServers(found);
    if (found.length) {
      setServer(found[0]);
      setFeedback(`${found.length} sunucu bulundu. Adresi nöbetçiyle doğrulayın.`);
    } else {
      setFeedback("Sunucu bulunamadı. Adresi elle girebilirsiniz.");
    }
  };

  const handleConnect = async () => {
    if (!server.trim() || !secret.trim()) {
      setFeedback("Sunucu adresi ve bağlantı anahtarı gereklidir.");
      throw new Error("Eksik alan");
    }
    await onConnect(pcId, server.trim(), secret.trim(), allowInsecure);
  };

  return (
    <div className="relative w-screen h-screen flex items-center justify-center bg-[#0b0e11] overflow-hidden p-5">
      <img
        src="./assets/f4_twilight_bg.jpg"
        alt="Aksu MTAL"
        className="absolute inset-0 w-full h-full object-cover opacity-55 blur-sm scale-105 pointer-events-none"
      />

      <GlassCard
        surface="frosted"
        tintColor="#101824cc"
        className="relative z-10 w-full max-w-md rounded-[30px] p-6 text-white space-y-4"
      >
        <div className="flex items-center gap-3">
          <img src="./assets/aksu-logo.png" alt="Aksu MTAL" className="w-10 h-10 object-contain" />
          <div>
            <div className="text-[11px] font-bold tracking-[0.16em] uppercase text-amber-300">
              Aksu MTAL • Kütüphane
            </div>
            <h1 className="text-lg font-extrabold">Öğrenci Bilgisayarı Bağlantısı</h1>
          </div>
        </div>

        <div className="flex items-end justify-between gap-2">
          <div className="flex-1">
            <GlassSelect
              label="Bilgisayar Kimliği"
              value={pcId}
              onValueChange={(v) => v && setPcId(v)}
              options={PC_OPTIONS}
            />
          </div>
          <GlassActionButton
            pendingLabel="Aranıyor"
            successLabel="Bulundu"
            resetAfter={2000}
            onAction={handleScan}
          >
            Sunucu Ara
          </GlassActionButton>
        </div>

        <div className="space-y-1.5">
          <label className="text-xs text-white/75 font-medium block">Sunucu Adresi</label>
          <GlassInput
            placeholder="wss://kutuphane.okul:8443"
            value={server}
            onChange={(e) => setServer(e.target.value)}
            start={<Server className="size-3.5 opacity-70" />}
            className="w-full"
          />
          {servers.length > 1 && (
            <div className="flex flex-wrap gap-1.5 pt-1">
              {servers.map((s) => (
                <GlassButton key={s} size="sm" onClick={() => setServer(s)}>
                  {s}
                </GlassButton>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-1.5">
          <label className="text-xs text-white/75 font-medium block">Bağlantı Anahtarı</label>
          <GlassInput
            type="password"
            placeholder="AKSU_AGENT_SECRET"
            value={secret}
            onChange={(e) => setSecret(e.target.value)}
            className="w-full"
          />
          <p className="text-[11px] text-white/60">Anahtar bu ekrandan diske kaydedilmez.</p>
        </div>

        <Switch
          checked={allowInsecure}
          onChange={setAllowInsecure}
          label="İzole test ağında şifresiz (ws://) bağlantıya izin ver"
          size="sm"
        />

        {feedback && <p className="text-xs font-semibold text-amber-300">{feedback}</p>}

        <div className="flex items-center justify-between gap-3 pt-2">
          <GlassButton onClick={() => onDemo(pcId)}>Demo Aç</GlassButton>
          <GlassActionButton
            material="tinted"
            className="bg-amber-400 text-neutral-950"
            pendingLabel="Bağlanıyor"
            successLabel="Bağlandı"
            errorLabel="Başarısız"
            resetAfter={2000}
            onAction={handleConnect}
          >
            Bağlan
          </GlassActionButton>
        </div>
      </GlassCard>
    </div>
  );
}
