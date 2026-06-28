contract Base {}

contract Derived is Base {
    function make() public returns (Base) {
        return new Base();
    }
}
