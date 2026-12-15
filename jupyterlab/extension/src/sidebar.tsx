import * as React from "react";

export interface LauncherCard {
  commandId: string;
  title: string;
  subtitle: string;
}

export const DataMiningSidebar: React.FC<{
  cards: LauncherCard[];
  onOpen: (commandId: string) => void;
}> = ({ cards, onOpen }) => (
  <div
    style={{
      padding: 12,
      display: "flex",
      flexDirection: "column",
      gap: 10,
      fontFamily: "var(--jp-ui-font-family, sans-serif)",
    }}
  >
    <h3 style={{ margin: "0 0 4px 0", fontSize: 15 }}>Data Mining Platform</h3>
    <p style={{ margin: "0 0 6px 0", fontSize: 12, opacity: 0.8 }}>
      Quick access to SQL, shared projects, visual workflows, and algorithm packages.
    </p>
    {cards.map((card) => (
      <button
        key={card.commandId}
        type="button"
        onClick={() => onOpen(card.commandId)}
        style={{
          textAlign: "left",
          padding: "10px 12px",
          borderRadius: 6,
          border: "1px solid var(--jp-border-color1, #cbd5e1)",
          background: "var(--jp-layout-color1, #ffffff)",
          color: "var(--jp-ui-font-color1, #111827)",
          cursor: "pointer",
        }}
      >
        <div style={{ fontWeight: 600, fontSize: 13 }}>{card.title}</div>
        <div style={{ fontSize: 11, opacity: 0.75, marginTop: 2 }}>
          {card.subtitle}
        </div>
      </button>
    ))}
  </div>
);
