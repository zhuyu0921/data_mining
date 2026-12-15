import {
  JupyterFrontEnd,
  JupyterFrontEndPlugin,
} from "@jupyterlab/application";
import { ICommandPalette, MainAreaWidget } from "@jupyterlab/apputils";
import { ReactWidget, listIcon } from "@jupyterlab/ui-components";
import * as React from "react";

import { PlatformApiClient } from "./api-client";
import { OperatorCanvas } from "./operator-canvas";
import { PackageAdmin } from "./package-admin";
import { ProjectBrowser } from "./project-browser";
import { DataMiningSidebar, type LauncherCard } from "./sidebar";
import { SqlWorkbench } from "./sql-workbench";

const plugin: JupyterFrontEndPlugin<void> = {
  id: "@dm-platform/sql-workbench:plugin",
  autoStart: true,
  requires: [ICommandPalette],
  activate: (app: JupyterFrontEnd, palette: ICommandPalette) => {
    const client = new PlatformApiClient();
    const sqlCommandId = "sql-workbench:open";
    const projectsCommandId = "dm-platform:projects-open";
    const canvasCommandId = "dm-platform:operator-canvas-open";
    const packagesCommandId = "dm-platform:packages-open";

    app.commands.addCommand(sqlCommandId, {
      label: "SQL Workbench",
      caption: "Open the data mining SQL workbench",
      execute: () => {
        const content = ReactWidget.create(
          React.createElement(SqlWorkbench, { client })
        );
        content.id = "dm-platform-sql-workbench";
        content.title.label = "SQL Workbench";
        content.title.closable = true;
        const widget = new MainAreaWidget({ content });
        app.shell.add(widget, "main");
        app.shell.activateById(widget.id);
      },
    });

    app.commands.addCommand(projectsCommandId, {
      label: "Shared Projects",
      caption: "Create and browse authorized shared projects",
      execute: () => {
        const content = ReactWidget.create(
          React.createElement(ProjectBrowser, { client })
        );
        content.id = "dm-platform-project-browser";
        content.title.label = "Shared Projects";
        content.title.closable = true;
        const widget = new MainAreaWidget({ content });
        app.shell.add(widget, "main");
        app.shell.activateById(widget.id);
      },
    });

    app.commands.addCommand(canvasCommandId, {
      label: "Operator Canvas",
      caption: "Author typed operator workflows",
      execute: () => {
        const content = ReactWidget.create(
          React.createElement(OperatorCanvas, { client })
        );
        content.id = "dm-platform-operator-canvas";
        content.title.label = "Operator Canvas";
        content.title.closable = true;
        const widget = new MainAreaWidget({ content });
        app.shell.add(widget, "main");
        app.shell.activateById(widget.id);
      },
    });

    app.commands.addCommand(packagesCommandId, {
      label: "Algorithm Packages",
      caption: "View or publish administrator algorithm packages",
      execute: () => {
        const content = ReactWidget.create(
          React.createElement(PackageAdmin, { client, isAdmin: true })
        );
        content.id = "dm-platform-package-admin";
        content.title.label = "Algorithm Packages";
        content.title.closable = true;
        const widget = new MainAreaWidget({ content });
        app.shell.add(widget, "main");
        app.shell.activateById(widget.id);
      },
    });

    palette.addItem({ command: sqlCommandId, category: "Data Mining" });
    palette.addItem({ command: projectsCommandId, category: "Data Mining" });
    palette.addItem({ command: canvasCommandId, category: "Data Mining" });
    palette.addItem({ command: packagesCommandId, category: "Data Mining" });

    // Prominent left-sidebar panel so all 4 custom features are 1 click away.
    const cards: LauncherCard[] = [
      {
        commandId: sqlCommandId,
        title: "SQL Workbench",
        subtitle: "Run read-only SQL queries & create data sources",
      },
      {
        commandId: projectsCommandId,
        title: "Shared Projects",
        subtitle: "Create projects & inspect view/edit mounts",
      },
      {
        commandId: canvasCommandId,
        title: "Operator Canvas",
        subtitle: "Build & validate typed operator workflows",
      },
      {
        commandId: packagesCommandId,
        title: "Algorithm Packages",
        subtitle: "Browse & publish versioned algorithm wheels",
      },
    ];
    const sidebar = ReactWidget.create(
      React.createElement(DataMiningSidebar, {
        cards,
        onOpen: (id) => {
          void app.commands.execute(id);
        },
      })
    );
    sidebar.id = "dm-platform-sidebar";
    sidebar.title.icon = listIcon;
    sidebar.title.caption = "Data Mining Platform";
    app.shell.add(sidebar, "left", { rank: 200 });
  },
};

export default plugin;
