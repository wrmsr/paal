.text
.balign 16
.globl main
main:
	sd fp, -16(sp)
	sd ra, -8(sp)
	add fp, sp, -16
	add sp, sp, -16
	li t0, 16
	sub sp, sp, t0
	mv t0, sp
	add t1, t0, 0
	li t0, 9223372036854775807
	sd t0, 0(t1)
	li a7, 8
	li a6, 7
	li a5, 6
	li a4, 5
	li a3, 4
	li a2, 3
	li a1, 2
	li a0, 1
	call myfunc
	li t0, -16
	sub sp, sp, t0
	li a0, 0
	add sp, fp, 16
	ld ra, 8(fp)
	ld fp, 0(fp)
	ret
.type main, @function
.size main, .-main
/* end function main */

.section .note.GNU-stack,"",@progbits
