import { useState } from "react";
import { Link } from "react-router-dom";
import { Building2, MapPin, AlertTriangle, DoorClosed, Shield, Layers } from "lucide-react";
import { PageHeader, PciBadge, PciBar, EmptyState } from "@/components/cleannode/UiBits";
import { useCleanNode } from "@/context/CleanNodeContext";
import { facilityAvgPci, facilityAlerts, facilityOccupancy, cubicleList } from "@/lib/cleannode";

const ZONES = [
  { id: "all", label: "All Monitored Wards" },
  { id: "Ward 153", label: "Ward 153 (South Zone - Jayanagar)" },
  { id: "Ward 111", label: "Ward 111 (East Zone - Cubbon Park)" },
  { id: "Ward 80", label: "Ward 80 (East Zone - Indiranagar)" },
  { id: "Ward 151", label: "Ward 151 (South Zone - Koramangala)" },
  { id: "Ward 84", label: "Ward 84 (Mahadevapura - Whitefield)" },
];

export default function Facilities() {
  const { facilities, search } = useCleanNode();
  const [selectedWard, setSelectedWard] = useState("all");
  const q = search.trim().toLowerCase();

  let list = Object.values(facilities);

  if (selectedWard !== "all") {
    list = list.filter((f) => {
      const w = f.ward || (f.id.includes("Jayanagar") ? "Ward 153" : f.id.includes("Cubbon") ? "Ward 111" : "");
      return w === selectedWard;
    });
  }

  if (q) {
    list = list.filter((f) =>
      f.name.toLowerCase().includes(q) ||
      (f.ward && f.ward.toLowerCase().includes(q)) ||
      (f.zone && f.zone.toLowerCase().includes(q)) ||
      f.area_name.toLowerCase().includes(q) ||
      Object.values(f.cubicles).some((c) => c.id.toLowerCase().includes(q)),
    );
  }
  list.sort((a, b) => facilityAvgPci(a) - facilityAvgPci(b));

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-foreground">Municipal Ward Sanitation Assets</h1>
            <span className="rounded bg-primary/15 px-2 py-0.5 text-[10px] font-bold text-primary ring-1 ring-primary/20">
              ADMINISTRATIVE VIEW ONLY
            </span>
          </div>
          <p className="text-sm text-muted-foreground">
            Bruhat Bengaluru Mahanagara Palike (BBMP) · {Object.keys(facilities).length} Monitored Public Restroom Complexes
          </p>
        </div>
        <div className="flex items-center gap-2 rounded-lg bg-muted/60 px-3 py-1.5 text-xs text-muted-foreground">
          <Shield className="size-4 text-emerald-500" />
          <span>Chief Health Officer &amp; Executive Engineer Oversight</span>
        </div>
      </div>

      {/* Ward selector filter tabs */}
      <div className="flex flex-wrap items-center gap-2 border-b border-border pb-3">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground mr-1">
          <Layers className="size-3.5" /> Ward Filter:
        </span>
        {ZONES.map((zone) => (
          <button
            key={zone.id}
            onClick={() => setSelectedWard(zone.id)}
            className={`rounded-lg px-3 py-1 text-xs font-medium transition-colors ${
              selectedWard === zone.id
                ? "bg-primary text-primary-foreground shadow-sm"
                : "bg-muted/70 text-muted-foreground hover:bg-muted hover:text-foreground"
            }`}
          >
            {zone.label}
          </button>
        ))}
      </div>

      {list.length === 0 ? (
        <EmptyState message="No facilities match the selected ward filter or search query." />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3" data-testid="facility-grid">
          {list.map((f) => {
            const pci = facilityAvgPci(f);
            const cubs = cubicleList(f);
            const wardNo = f.ward || (f.id.includes("Jayanagar") ? "Ward 153" : f.id.includes("Cubbon") ? "Ward 111" : "Ward 153");
            const zoneName = f.zone || (f.id.includes("Jayanagar") ? "South Zone" : f.id.includes("Cubbon") ? "East Zone" : "South Zone");

            return (
              <Link
                key={f.id}
                to={`/facilities/${f.id}`}
                className="panel group p-5 transition-transform hover:-translate-y-1 relative overflow-hidden"
                data-testid={`facility-card-${f.id}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-center gap-2.5">
                    <span className="grid size-10 place-items-center rounded-lg bg-primary/10 text-primary">
                      <Building2 className="size-5" />
                    </span>
                    <div className="min-w-0">
                      <p className="truncate font-semibold text-foreground group-hover:text-primary">{f.name}</p>
                      <div className="flex items-center gap-1.5 text-xs text-muted-foreground">
                        <MapPin className="size-3" />
                        <span className="font-medium text-foreground/80">{wardNo}</span>
                        <span>· {zoneName}</span>
                      </div>
                    </div>
                  </div>
                  <PciBadge value={pci} showLabel={false} />
                </div>

                <div className="mt-2.5 flex items-center justify-between text-[11px] text-muted-foreground">
                  <span>{f.blocks.join(", ")} Blocks</span>
                  <span className="font-mono">{f.area_name}</span>
                </div>

                <div className="mt-3"><PciBar value={pci} /></div>
                <div className="mt-4 grid grid-cols-3 gap-2 text-center">
                  <Stat icon={DoorClosed} label="Cubicles" value={cubs.length} />
                  <Stat icon={AlertTriangle} label="Alerts" value={facilityAlerts(f)} danger={facilityAlerts(f) > 0} />
                  <Stat label="Occupied" value={`${facilityOccupancy(f)}/${cubs.length}`} />
                </div>
              </Link>
            );
          })}
        </div>
      )}
    </div>
  );
}

function Stat({ icon: Icon, label, value, danger }) {
  return (
    <div className="rounded-lg bg-muted/60 py-2">
      <p className={`font-mono text-lg font-bold ${danger ? "text-danger" : "text-foreground"}`}>{value}</p>
      <p className="text-[11px] uppercase tracking-wide text-muted-foreground">{label}</p>
    </div>
  );
}
