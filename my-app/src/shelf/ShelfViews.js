import { AppstoreOutlined, UnorderedListOutlined } from '@ant-design/icons';

export default function ShelfViews({ grid, onChange }) {
    return (
        <div className="catalog-views" role="group" aria-label="收藏展示方式">
            <button type="button" aria-pressed={grid} onClick={() => onChange(true)}>
                <AppstoreOutlined aria-hidden="true" />书架
            </button>
            <button type="button" aria-pressed={!grid} onClick={() => onChange(false)}>
                <UnorderedListOutlined aria-hidden="true" />列表
            </button>
        </div>
    );
}
