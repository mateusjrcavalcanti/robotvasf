import QtQuick 2.15
ListModel {
    id: stable
    dynamicRoles: true
    property var items: []
    property string keyField: "key"
    function synchronize() {
        var values = items || []
        for (var i=0; i<values.length; ++i) {
            var item = values[i]
            var key = String(item[keyField] === undefined ? i : item[keyField])
            var signature = JSON.stringify(item)
            var found = -1
            for (var j=i; j<count; ++j) if (get(j).itemKey === key) { found=j; break }
            if (found < 0) insert(i,{itemKey:key, signature:signature, payload:item})
            else {
                if (found !== i) move(found,i,1)
                if (get(i).signature !== signature) set(i,{itemKey:key,signature:signature,payload:item})
            }
        }
        if (count>values.length) remove(values.length,count-values.length)
    }
    onItemsChanged: synchronize()
    onKeyFieldChanged: synchronize()
    Component.onCompleted: synchronize()
}
