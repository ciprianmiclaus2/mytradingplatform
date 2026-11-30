import type { ComponentType } from 'react'
import type { Pane } from '../dashboard/types'
import type { BrokerAccountView, Portfolio, StrategySchema } from '../types/api'

export interface PaneProps {
  pane: Pane
  /** Replace the pane's configuration (persisted with the layout). */
  onConfigChange: (config: Record<string, unknown>) => void
  /** Ask to remove this pane (the dashboard confirms first). */
  onRemove?: () => void
}

/** Collects a new pane's starting configuration before it is added (e.g. a web page's URL). */
export interface PaneSetupProps {
  onCreate: (config: Record<string, unknown>) => void
  onCancel: () => void
}

export interface PaneDefinition {
  type: string
  /** Default title for new panes of this type. */
  title: string
  description: string
  component: ComponentType<PaneProps>
  defaultSize: { w: number; h: number }
  minSize: { w: number; h: number }
  defaultConfig: () => Record<string, unknown>
  /** Shown when the pane is chosen from "Add pane"; the pane is added only once it calls onCreate. */
  setup?: ComponentType<PaneSetupProps>
  /**
   * Automatic tab label from the pane's configuration, e.g. "RSI · Main Portfolio".
   * Return undefined when it cannot be worked out yet; the pane title is used instead.
   */
  label?: (pane: Pane, data: LabelData) => string | undefined
}

/** Backend data available for building labels (undefined while loading). */
export interface LabelData {
  portfolios: Portfolio[] | undefined
  strategies: StrategySchema[] | undefined
  /** Broker accounts as of the last SnapTrade refresh ([] when SnapTrade is not set up). */
  accounts: BrokerAccountView[] | undefined
}
