import Foundation
import Security

let args = CommandLine.arguments
guard args.count == 3 else { exit(2) }
let key: [String: Any] = [
    kSecClass as String: kSecClassGenericPassword,
    kSecAttrService as String: "Burrow.Cloudflare",
    kSecAttrAccount as String: args[2]
]
func check(_ status: OSStatus) {
    if status != errSecSuccess {
        FileHandle.standardError.write(Data("Keychain status: \(status)\n".utf8))
        exit(1)
    }
}
switch args[1] {
case "save":
    let data = FileHandle.standardInput.readDataToEndOfFile()
    guard !data.isEmpty else { exit(2) }
    var item = key
    item[kSecValueData as String] = data
    item[kSecAttrAccessible as String] = kSecAttrAccessibleWhenUnlockedThisDeviceOnly
    check(SecItemAdd(item as CFDictionary, nil))
case "read":
    var query = key
    query[kSecReturnData as String] = true
    var result: CFTypeRef?
    check(SecItemCopyMatching(query as CFDictionary, &result))
    guard let data = result as? Data else { exit(1) }
    FileHandle.standardOutput.write(data)
case "delete":
    check(SecItemDelete(key as CFDictionary))
default:
    exit(2)
}
