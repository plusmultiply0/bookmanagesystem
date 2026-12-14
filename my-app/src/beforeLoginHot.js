import Rankings from './preview/Rankings';
import { previewActions } from './preview/GuestActions';

export function PreviewHotRanking() {
    return <Rankings renderActions={previewActions} />;
}
