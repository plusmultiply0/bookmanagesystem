import { useOutletContext } from 'react-router-dom';
import Rankings from './preview/Rankings';

export function HotRanking() {
    const { renderActions, revisions } = useOutletContext();
    return <Rankings renderActions={renderActions} revisions={revisions} />;
}
