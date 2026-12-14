import Catalog from './preview/Catalog';
import { previewActions } from './preview/GuestActions';

export function BookPreview() {
    return <Catalog renderActions={previewActions} />;
}
