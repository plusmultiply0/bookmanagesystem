import { useState } from 'react';
import { WalletOutlined, ClockCircleOutlined, CheckCircleOutlined, FileTextOutlined } from '@ant-design/icons';
import { Button, Modal, message, Form, Input, Select, Table } from 'antd';
import { memberApi as axios } from './api/session';
import { getReaderLoans } from './api/books';
import useReaderList from './member/useReaderList';
import { charge } from './loans/loanDates';
import { Summary, useClock } from './loans/Summary';

const uniPost = (url, data) => axios.post(url, data);

export function DefaultRecord({ username }) {
    const source = useReaderList(getReaderLoans, username);
    const now = useClock();
    const [filter, setFilter] = useState('all');
    const rows = (source.items || []).map(row => ({ ...row, bill: charge(row, now) }));
    const unknown = rows.filter(row => !row.bill);
    const records = rows.filter(row => row.bill?.days > 0);
    const unpaid = records.filter(row => !row.bill.paid);
    const open = records.filter(row => Number(row.isreturnbook) === 0);
    const paid = records.filter(row => row.bill.paid);
    const sum = unpaid.reduce((total, row) => total + row.bill.amount, 0);
    const visible = { all: records, unpaid, open, paid }[filter];
    return (
        <>
            <Summary label="违约概览" active={filter} onSelect={setFilter} metrics={[
                ['unpaid', '待缴罚金', WalletOutlined, source.items && sum.toFixed(2), '元', 'red'],
                ['open', '逾期未还', ClockCircleOutlined, source.items && open.reduce((n, row) => n + row.bill.count, 0), '册', 'amber'],
                ['paid', '已缴记录', CheckCircleOutlined, source.items && paid.length, '笔', 'green'],
                ['all', '违约记录', FileTextOutlined, source.items && records.length, '条', 'blue'],
            ]} />
            {unknown.length > 0 && <p role="alert">有 {unknown.length} 条记录缺少有效时间或数量，未计入费用，请联系管理员核对。</p>}
            <Table columns={defaultColumns} dataSource={visible.map(row => ({
                ...row, fine: row.bill.amount, overduedays: row.bill.days,
            }))} />
        </>
    );
}

const defaultColumns = [
    // {
    //     title: '序号',
    //     dataIndex: 'id',
    //     key: 'id',
    // },
    {
        title: '图书名称',
        dataIndex: 'name',
        key: 'name',
    },
    {
        title: '借阅人',
        dataIndex: 'borrowusr',
        key: 'borrowusr',
    },
    {
        title: '借阅日期',
        dataIndex: 'borrowdate',
        key: 'borrowdate',
    },
    {
        title: '借阅数量',
        dataIndex: 'number',
        key: 'number',
    },
    {
        title: '超期天数',
        dataIndex: 'overduedays',
        key: 'overduedays',
    },
    {
        title: '应还日期',
        dataIndex: 'shouldreturndate',
        key: 'shouldreturndate',
    },
    {
        title: '应缴罚金',
        dataIndex: 'fine',
        key: 'fine',
        render: (fine) => <p>{fine}元</p>
    },
    {
        title: '操作',
        key: 'action',
        render: (_, record) => (
            <Space size="middle">
                <PayFine data={record} />
            </Space>
        )
    },
]

const PayFine = (props) => {
    let data = props.data
    // console.log(data)

    const [payfine, setpayfine] = useState(data.ispayfine)
    const [messageApi, contextHolder] = message.useMessage();
    const [visible, setVisible] = useState(false);

    // 处理点击缴费后的情况
    const onCreate = async(values) => {
        // setData([...data, values]);
        setVisible(false);

        const self = window.localStorage.getItem('loggedUser')

        const newValue = {
            username: self,
            name: data.name,
        }
        const res1 = await uniPost('http://127.0.0.1:5000/defaultpay', newValue)

        messageApi.open({
            type: 'success',
            content: '缴纳成功！',
        });
        setpayfine(1)
    };

    const handleClick = async() => {
        // 未还书，提示先还书
        // if (data.isreturnbook == 0) {
        //     confirm({
        //         title: '提示',
        //         icon: <ExclamationCircleFilled />,
        //         content: '缴纳罚金前，请将图书尽数归还！',
        //         okText: '去还书',
        //         cancelText: '取消',
        //         onOk() {
        //             navigate('/home/borrowList')
        //         },
        //         onCancel() {

        //         },
        //     });
        // }else{
        //     // 显示缴费表单
        //     setVisible(true)
        // }

        // 可以直接缴费
        setVisible(true)
    }

    const finetext = payfine == 0 ? '缴纳罚金' : '已缴纳'
    const finebutton = payfine == 0 ? false : true

    return (
        <>
            {contextHolder}
            <Button type="primary" danger onClick={handleClick} disabled={finebutton}>{finetext}</Button>
            <PayFineForm visible={visible} onCreate={onCreate} onCancel={() => setVisible(false)} fine={data.fine}/>
        </>
    )
}

const PayFineForm = ({ visible, onCreate, onCancel,fine })=>{
    const [form] = Form.useForm();

    const handleOk = () => {
        form.validateFields().then((values) => {
            onCreate(values);
            form.resetFields();
        });
    };

    const handleCancel = () => {
        form.resetFields();
        onCancel();
    };

    return (
        <Modal open={visible} title="图书违约缴费" okText="确认" cancelText="取消" onCancel={handleCancel} onOk={handleOk}>
            <Form form={form} layout="vertical" name="form_in_modal">
                <Form.Item>
                    <Select
                        defaultValue="school"
                        style={{
                            width: 120,
                        }}
                        // onChange={handleChange}
                        options={[
                            {
                                value: 'school',
                                label: '校园卡号',
                            },
                            {
                                value: 'bank',
                                label: '银行卡号',
                            },
                        ]}
                    />
                </Form.Item>
                <Form.Item name="cardnumber" label="卡号" rules={[{ required: true, message: '请输入卡号！' }]}>
                    <Input />
                </Form.Item>
                <Form.Item name="password" label="密码" rules={[{ required: true, message: '请输入密码！' }]}>
                    <Input.Password />
                </Form.Item>
                <Form.Item name="payfine" label="缴费金额">
                    <Input disabled defaultValue={fine+'元'}/>
                </Form.Item>
            </Form>
        </Modal>
    );
}
