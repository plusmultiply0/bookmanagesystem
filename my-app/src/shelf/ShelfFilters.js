import { FilterOutlined, SortAscendingOutlined } from '@ant-design/icons';
import { orders } from './query';
import './ShelfFilters.css';

const choices = { all: '全部', available: '可借', empty: '已借完', borrowed: '在借' };

export default function ShelfFilters({ status, setStatus, category, setCategory, categories, loanReady, order, setOrder }) {
    return (
        <div className="shelf-filters">
            <div role="group" aria-label="收藏状态" className="shelf-scopes">
                {Object.entries(choices).map(([value, label]) => (
                    <button key={value} type="button" aria-pressed={status === value}
                        disabled={value === 'borrowed' && !loanReady} onClick={() => setStatus(value)}>
                        {label}
                    </button>
                ))}
            </div>
            <label className="shelf-select">
                <FilterOutlined aria-hidden="true" />
                <select aria-label="图书分类" value={category} onChange={event => setCategory(event.target.value)}>
                    <option value="">全部分类</option>
                    {categories.map(type => <option key={type} value={type}>{type}</option>)}
                </select>
            </label>
            <label className="shelf-select">
                <SortAscendingOutlined aria-hidden="true" />
                <select aria-label="收藏排序" value={order} onChange={event => setOrder(event.target.value)}>
                    {Object.entries(orders).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
                </select>
            </label>
        </div>
    );
}
