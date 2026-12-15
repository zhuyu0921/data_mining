import * as React from "react";

import type { PlatformApiClient, PublishedPackageSummary } from "./api-client";

export interface PackageAdminProps {
  client: PlatformApiClient;
  isAdmin?: boolean;
}

export const PackageAdmin: React.FC<PackageAdminProps> = ({
  client,
  isAdmin = false,
}) => {
  const [packages, setPackages] = React.useState<PublishedPackageSummary[]>([]);
  const [manifestText, setManifestText] = React.useState<string>("");
  const [wheelFile, setWheelFile] = React.useState<File | null>(null);
  const [status, setStatus] = React.useState<string | null>(null);
  const [error, setError] = React.useState<string | null>(null);

  React.useEffect(() => {
    let active = true;
    client
      .listPackages()
      .then((items) => {
        if (active) {
          setPackages(items);
        }
      })
      .catch((err: unknown) => {
        if (active) {
          setError(
            err instanceof Error ? err.message : "Failed to load packages"
          );
        }
      });
    return () => {
      active = false;
    };
  }, [client]);

  const handlePublish = async () => {
    if (!isAdmin || !wheelFile || !manifestText.trim()) {
      return;
    }
    setError(null);
    setStatus(null);
    try {
      const published = await client.publishPackage(manifestText, wheelFile);
      setPackages((prev) => [...prev, published]);
      setStatus(`Published ${published.package_id}@${published.version}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Publish failed");
    }
  };

  return (
    <div style={{ padding: 12 }}>
      <h3>Algorithm Packages</h3>
      {status && <div role="status">{status}</div>}
      {error && (
        <div role="alert" style={{ color: "#b91c1c", marginBottom: 8 }}>
          {error}
        </div>
      )}
      <ul>
        {packages.map((pkg) => (
          <li key={pkg.id}>
            <strong>{pkg.display_name}</strong> ({pkg.package_id}@{pkg.version})
          </li>
        ))}
      </ul>

      <section aria-label="Publish package" style={{ marginTop: 12 }}>
        <h4>Publish New Version (Admin Only)</h4>
        {!isAdmin && <p>Only administrators can publish algorithm packages.</p>}
        <div style={{ marginBottom: 6 }}>
          <label>
            Manifest JSON
            <textarea
              aria-label="Manifest JSON"
              rows={4}
              style={{ display: "block", width: "100%" }}
              disabled={!isAdmin}
              value={manifestText}
              onChange={(e) => setManifestText(e.target.value)}
            />
          </label>
        </div>
        <div style={{ marginBottom: 6 }}>
          <input
            aria-label="Wheel file"
            type="file"
            accept=".whl"
            disabled={!isAdmin}
            onChange={(e) => setWheelFile(e.target.files?.[0] ?? null)}
          />
        </div>
        <button
          type="button"
          disabled={!isAdmin || !wheelFile || !manifestText.trim()}
          onClick={() => void handlePublish()}
        >
          Publish Package
        </button>
      </section>
    </div>
  );
};
