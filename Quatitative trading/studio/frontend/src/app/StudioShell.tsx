import {HomePageLayout} from './layouts/HomePageLayout';
import {MarketPageLayout} from './layouts/MarketPageLayout';
import {ComparePageLayout} from './layouts/ComparePageLayout';
import {LibraryPageLayout} from './layouts/LibraryPageLayout';
import {StrategiesPageLayout} from './layouts/StrategiesPageLayout';
import {DatasetsPageLayout} from './layouts/DatasetsPageLayout';
import {ResearchPageLayout} from './layouts/ResearchPageLayout';
import {MlPageLayout} from './layouts/MlPageLayout';
import {ForwardPageLayout} from './layouts/ForwardPageLayout';
import {BacktestsPageLayout} from './layouts/BacktestsPageLayout';
import {IconSprite} from './layouts/IconSprite';
import {TopBar} from './layouts/TopBar';
import {CommandRail} from './layouts/CommandRail';
import {RunSidebar} from './layouts/RunSidebar';
import {ActivityDrawer} from './layouts/ActivityDrawer';
import {UniverseModal} from './layouts/UniverseModal';
import {HistoryModal} from './layouts/HistoryModal';
import {SettingsModal} from './layouts/SettingsModal';
import {HelpModal} from './layouts/HelpModal';
import {CommandModal} from './layouts/CommandModal';
export function StudioShell(){return (
<>
  <a className={"skip-link"} href={"#workspace"}>{"Skip to workspace"}</a>
  <IconSprite />
  <div className={"app-shell"}>
    {"\n"}
    <TopBar />
    {"\n"}
    <CommandRail />
    {"\n"}
    <div className={"body-shell"}>
      {"\n"}
      <RunSidebar />
      {"\n"}
      <main className={"workspace"} id={"workspace"}>
        {"\n"}
        <HomePageLayout />
        {"\n"}
        <MarketPageLayout />
        {"\n"}
        <ComparePageLayout />
        {"\n"}
        <LibraryPageLayout />
        {"\n"}
        <StrategiesPageLayout />
        {"\n"}
        <DatasetsPageLayout />
        {"\n"}
        <ResearchPageLayout />
        {"\n"}
        <MlPageLayout />
        {"\n"}
        <ForwardPageLayout />
        {"\n"}
        <BacktestsPageLayout />
        {"\n"}
      </main>
      {"\n"}
    </div>
    {"\n"}
  </div>
  <ActivityDrawer />
  <UniverseModal />
  <HistoryModal />
  <SettingsModal />
  <HelpModal />
  <CommandModal />
  <div className={"toast-region"} id={"toastRegion"} aria-live={"polite"} />
</>
);}
